"""
Service Bus Queue Trigger: Process AI Extraction

Triggered by messages in transcript-ai-extraction queue
Performs AI extraction on stored transcripts (async from webhook)

Message format:
{
    "meeting_id": "abc-123",
    "bot_id": "xyz-456", 
    "user_id": "paul@webuildyourai.com",
    "client_id": "WebuildYourAI",
    "transcript_id": "transcript_abc-123"
}
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import get_cosmos_container, log_structured
from shared.ai_extraction import AIExtractionService
from shared.models import AITemplate

logger = logging.getLogger(__name__)


async def main(msg: func.ServiceBusMessage):
    logger.info('recall_process_ai_extraction triggered')
    
    try:
        # Parse message
        message_body = msg.get_body().decode('utf-8')
        message_data = json.loads(message_body)
        
        meeting_id = message_data.get("meeting_id")
        bot_id = message_data.get("bot_id")
        user_id = message_data.get("user_id")
        client_id = message_data.get("client_id")
        transcript_id = message_data.get("transcript_id")
        
        logger.info(f"Processing AI extraction for meeting {meeting_id}, user {user_id}")
        
        # Get transcript from Cosmos
        transcripts_container = get_cosmos_container("recall-transcripts")
        try:
            transcript_doc = transcripts_container.read_item(
                item=transcript_id,
                partition_key=meeting_id
            )
        except Exception as e:
            logger.error(f"Transcript not found: {transcript_id} - {e}")
            raise  # Will retry via Service Bus
        
        transcript_data = transcript_doc.get("transcript_data", [])
        
        if not transcript_data:
            logger.error(f"Transcript data is empty for {meeting_id}")
            return  # Complete message, nothing to process
        
        # Get user's active AI templates
        templates_container = get_cosmos_container("recall-templates")
        query_templates = f"SELECT * FROM c WHERE c.user_id = '{user_id}' AND c.is_active = true"
        user_templates = list(templates_container.query_items(query_templates, partition_key=user_id))
        
        # Apply AI extraction
        ai_service = AIExtractionService()
        
        if user_templates:
            template = AITemplate(**user_templates[0])
            extraction_results = await ai_service.extract_insights(transcript_data, template)
            template_id = user_templates[0].get("id")
            template_name = template.template_name
        else:
            extraction_results = await ai_service.extract_default_summary(transcript_data)
            template_id = None
            template_name = "Default Summary"
        
        # Store AI extraction in recall-extractions container
        extractions_container = get_cosmos_container("recall-extractions")
        extraction_doc = {
            "id": f"extraction_{meeting_id}",
            "meeting_id": meeting_id,
            "bot_id": bot_id,
            "user_id": user_id,
            "client_id": client_id,
            "extraction_results": extraction_results,
            "template_id": template_id,
            "template_name": template_name,
            "created_at": datetime.utcnow().isoformat()
        }
        extractions_container.upsert_item(extraction_doc)
        
        log_structured(
            correlation_id=meeting_id,
            event_type="ai_extraction_completed",
            data={
                "meeting_id": meeting_id,
                "bot_id": bot_id,
                "user_id": user_id,
                "template_name": template_name
            }
        )
        
        logger.info(f"AI extraction completed for meeting {meeting_id}")
        
    except Exception as e:
        logger.error(f"AI extraction processing failed: {e}", exc_info=True)
        raise  # Will retry via Service Bus dead letter queue after max retries
