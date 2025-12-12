"""
Service Bus Queue Trigger: Process AI Extraction

Triggered by messages in recall-extraction queue
Performs AI extraction on preprocessed transcripts (async from preprocessing)

Message format:
{
    "meeting_id": "abc-123",
    "bot_id": "xyz-456", 
    "user_id": "paul@webuildyourai.com",
    "client_id": "WebuildYourAI",
    "preprocessed_id": "extraction_abc-123"
}
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import get_cosmos_container, log_structured, get_openai_api_key
from shared.ai_extraction import AIExtractionService
from shared.application_logging_sync import log_info_sync, log_error_sync

logger = logging.getLogger(__name__)


async def main(msg: func.ServiceBusMessage):
    logger.info('[AI-EXTRACTION] recall_process_ai_extraction triggered')
    
    # Initialize OpenAI API key from Key Vault
    try:
        get_openai_api_key()
    except Exception as e:
        logger.error(f"[AI-EXTRACTION] Failed to retrieve OpenAI API key: {e}")
        raise
    
    try:
        # Parse message
        message_body = msg.get_body().decode('utf-8')
        message_data = json.loads(message_body)
        
        meeting_id = message_data.get("meeting_id")
        bot_id = message_data.get("bot_id")
        user_id = message_data.get("user_id")
        client_id = message_data.get("client_id")
        preprocessed_id = message_data.get("preprocessed_id")
        
        logger.info(f"[AI-EXTRACTION] Processing AI extraction for meeting {meeting_id}, bot_id {bot_id}")
        
        # Get preprocessed data from Cosmos
        preprocessed_container = get_cosmos_container("recall-preprocessed")
        logger.info(f"[AI-EXTRACTION] Fetching preprocessed data (id: {preprocessed_id})")
        
        try:
            preprocessed_doc = preprocessed_container.read_item(
                item=preprocessed_id,
                partition_key=meeting_id
            )
        except Exception as e:
            logger.error(f"[AI-EXTRACTION] Preprocessed data not found: {preprocessed_id} - {e}")
            raise  # Will retry via Service Bus
        
        semantic_input = preprocessed_doc.get("semantic_input", {})
        
        if not semantic_input or not semantic_input.get("transcript"):
            logger.error(f"[AI-EXTRACTION] Preprocessed data is incomplete for {meeting_id}")
            return  # Complete message, nothing to process
        
        logger.info(f"[AI-EXTRACTION] Found preprocessed data with {len(semantic_input.get('transcript', []))} transcript entries")
        
        # Initialize AI service
        ai_service = AIExtractionService()
        
        # Run the full Agent Builder workflow
        logger.info(f"[AI-EXTRACTION] Invoking Agent Builder workflow for meeting {meeting_id}")
        extraction_results = await ai_service.extract_from_meeting(
            user_id=user_id,
            client_id=client_id,
            meeting_id=meeting_id,
            semantic_input=semantic_input,
            participants=semantic_input.get("participants", []),
            anonymisation=False,  # TODO: Get from user settings
            emailsummarisation=False  # TODO: Get from user settings
        )
        
        logger.info(f"[AI-EXTRACTION] Agent Builder workflow completed for meeting {meeting_id}")
        
        # Log extraction start to Cosmos
        log_info_sync(
            user_id=user_id,
            client_id=client_id,
            message=f"[RECALL] AI extraction completed successfully",
            correlation_id=bot_id,
            meeting_id=meeting_id,
            agent_code=extraction_results.get("agent_code"),
            participant_count=extraction_results.get("participant_count")
        )
        
        # Store AI extraction in recall-extractions container
        extractions_container = get_cosmos_container("recall-extractions")
        extraction_doc = {
            "id": f"extraction_{meeting_id}",
            "meeting_id": meeting_id,
            "bot_id": bot_id,
            "user_id": user_id,
            "client_id": client_id,
            "extraction_results": extraction_results,
            "template_id": None,
            "template_name": "Agent Builder Workflow",
            "created_at": datetime.utcnow().isoformat()
        }
        
        logger.info(f"[AI-EXTRACTION] Storing extraction results to recall-extractions container")
        extractions_container.upsert_item(extraction_doc)
        
        # Update ALL meeting records with this bot_id to mark extraction as complete
        meetings_container = get_cosmos_container("recall-meetings")
        query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
        
        meetings = list(meetings_container.query_items(
            query=query,
            enable_cross_partition_query=True
        ))
        
        logger.info(f"[AI-EXTRACTION] Found {len(meetings)} meeting(s) with bot_id {bot_id}")
        
        updated_at = datetime.utcnow().isoformat()
        for meeting in meetings:
            meeting["status"] = "completed"
            meeting["extraction_status"] = "completed"
            meeting["updated_at"] = updated_at
            meetings_container.upsert_item(meeting)
            logger.info(f"[AI-EXTRACTION] Updated meeting {meeting['meeting_id']} status to completed")
        
        log_structured(
            correlation_id=meeting_id,
            event_type="ai_extraction_completed",
            data={
                "meeting_id": meeting_id,
                "bot_id": bot_id,
                "user_id": user_id,
                "meeting_count": len(meetings),
                "template_name": "Agent Builder Workflow",
                "agent_code": extraction_results.get("agent_code"),
                "participant_count": extraction_results.get("participant_count")
            }
        )
        
        logger.info(f"[AI-EXTRACTION] AI extraction completed successfully for bot {bot_id}: {len(meetings)} meeting(s) updated")
        
    except Exception as e:
        logger.error(f"[AI-EXTRACTION] AI extraction processing failed: {e}", exc_info=True)
        
        # Log error to Cosmos if we have context
        try:
            log_error_sync(
                user_id=message_data.get("user_id", "unknown"),
                client_id=message_data.get("client_id", "default"),
                message=f"[RECALL] AI extraction failed with exception",
                correlation_id=message_data.get("bot_id", "unknown"),
                error=e,
                meeting_id=message_data.get("meeting_id", "unknown")
            )
        except:
            pass  # Don't fail if logging fails
        
        raise  # Will retry via Service Bus dead letter queue after max retries
