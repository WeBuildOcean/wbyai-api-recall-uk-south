"""
Service Bus Queue Trigger: Process AI Extraction

Triggered by messages in recall-extraction queue
Performs AI extraction on preprocessed transcripts (async from preprocessing)

Multi-User Joint Meeting Support:
- Processes LLM ONCE (single AI call)
- Creates separate recall-extractions documents for EACH user
- Sends tokenisation messages for EACH user (billing per user)
- Allows each user to access data via their own client_id in the SPA

CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting. Each user gets their own extraction document with id "extraction_{meeting_id}".

Message format:
{
    "bot_id": "xyz-456",
    "primary_meeting_id": "{user_id}_{calendar_event_id}",
    "primary_preprocessed_id": "extraction_{user_id}_{calendar_event_id}",
    "user_contexts": [
        {"meeting_id": "{user1_id}_{event_id}", "user_id": "f01496a0-...", "client_id": "ClientA"},
        {"meeting_id": "{user2_id}_{event_id}", "user_id": "a1b2c3d4-...", "client_id": "ClientB"}
    ]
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
        
        bot_id = message_data.get("bot_id")
        primary_meeting_id = message_data.get("primary_meeting_id") or message_data.get("meeting_id")
        primary_preprocessed_id = message_data.get("primary_preprocessed_id") or message_data.get("preprocessed_id")
        user_contexts = message_data.get("user_contexts", [])
        
        # Backward compatibility: if no user_contexts, build from old format
        if not user_contexts:
            user_contexts = [{
                "meeting_id": primary_meeting_id,
                "user_id": message_data.get("user_id"),
                "client_id": message_data.get("client_id", "default")
            }]
        
        logger.info(f"[AI-EXTRACTION] Processing for bot {bot_id}, {len(user_contexts)} user(s)")
        
        # Get preprocessed data from Cosmos (use primary/first user's document)
        preprocessed_container = get_cosmos_container("recall-preprocessed")
        logger.info(f"[AI-EXTRACTION] Fetching preprocessed data (id: {primary_preprocessed_id})")
        
        try:
            preprocessed_doc = preprocessed_container.read_item(
                item=primary_preprocessed_id,
                partition_key=primary_meeting_id
            )
        except Exception as e:
            logger.error(f"[AI-EXTRACTION] Preprocessed data not found: {primary_preprocessed_id} - {e}")
            raise  # Will retry via Service Bus
        
        semantic_input = preprocessed_doc.get("semantic_input", {})
        
        if not semantic_input or not semantic_input.get("transcript"):
            logger.error(f"[AI-EXTRACTION] Preprocessed data is incomplete for {primary_meeting_id}")
            return  # Complete message, nothing to process
        
        logger.info(f"[AI-EXTRACTION] Found preprocessed data with {len(semantic_input.get('transcript', []))} transcript entries")
        
        # Initialize AI service
        ai_service = AIExtractionService()
        
        # Use first user context for the AI extraction (results are shared)
        primary_context = user_contexts[0]
        primary_user_id = primary_context.get("user_id")
        primary_client_id = primary_context.get("client_id", "default")
        
        # Check user settings for anonymisation and email summarisation
        settings_container = get_cosmos_container("recall-settings")
        anonymisation_enabled = False
        emailsummarisation_enabled = True  # Enable by default for post-meeting emails

        try:
            user_settings = settings_container.read_item(
                item=primary_user_id,
                partition_key=primary_user_id
            )
            settings = user_settings.get("settings", {})
            anonymisation_enabled = settings.get("anonymisation", False)

            # Check if post-meeting emails are enabled
            post_meeting_settings = settings.get("post_meeting_emails", {})
            emailsummarisation_enabled = post_meeting_settings.get("enabled", True)

            logger.info(f"[AI-EXTRACTION] User settings: anonymisation={anonymisation_enabled}, email_summarisation={emailsummarisation_enabled}")
        except Exception as e:
            logger.info(f"[AI-EXTRACTION] No user settings found, using defaults: {e}")

        # Run the full Agent Builder workflow ONCE
        logger.info(f"[AI-EXTRACTION] Invoking Agent Builder workflow for bot {bot_id}")
        extraction_results = await ai_service.extract_from_meeting(
            user_id=primary_user_id,
            client_id=primary_client_id,
            meeting_id=primary_meeting_id,
            semantic_input=semantic_input,
            participants=semantic_input.get("participants", []),
            anonymisation=anonymisation_enabled,
            emailsummarisation=emailsummarisation_enabled
        )
        
        logger.info(f"[AI-EXTRACTION] Agent Builder workflow completed for bot {bot_id}")
        
        # Extract tokenisation messages BEFORE we pop them
        # We'll need to send copies for each user
        base_tokenisation_messages = extraction_results.pop("tokenisation_messages", [])
        
        # Store AI extraction for EACH user (so each can access via their client_id)
        extractions_container = get_cosmos_container("recall-extractions")
        meetings_container = get_cosmos_container("recall-meetings")
        
        for user_context in user_contexts:
            user_meeting_id = user_context.get("meeting_id")
            user_user_id = user_context.get("user_id")
            user_client_id = user_context.get("client_id", "default")
            
            # Create user-specific extraction document
            extraction_doc = {
                "id": f"extraction_{user_meeting_id}",
                "meeting_id": user_meeting_id,
                "bot_id": bot_id,
                "user_id": user_user_id,
                "client_id": user_client_id,
                "extraction_results": extraction_results,  # Same results for all
                "template_id": None,
                "template_name": "Agent Builder Workflow",
                "created_at": datetime.utcnow().isoformat()
            }
            
            extractions_container.upsert_item(extraction_doc)
            logger.info(f"[AI-EXTRACTION] Stored extraction for user {user_user_id}, meeting {user_meeting_id}")
            
            # Update this user's meeting record
            try:
                meeting = meetings_container.read_item(
                    item=user_meeting_id,
                    partition_key=user_meeting_id
                )
                meeting["status"] = "completed"
                meeting["extraction_status"] = "completed"
                meeting["updated_at"] = datetime.utcnow().isoformat()
                meetings_container.upsert_item(meeting)
                logger.info(f"[AI-EXTRACTION] Updated meeting {user_meeting_id} status to completed")
            except Exception as e:
                logger.warning(f"[AI-EXTRACTION] Could not update meeting {user_meeting_id}: {e}")
            
            # Log extraction success for this user
            log_info_sync(
                user_id=user_user_id,
                client_id=user_client_id,
                message=f"[RECALL] AI extraction completed successfully",
                correlation_id=bot_id,
                meeting_id=user_meeting_id,
                agent_code=extraction_results.get("agent_code"),
                participant_count=extraction_results.get("participant_count")
            )
        
        # Send tokenisation messages for EACH user (billing per user)
        if base_tokenisation_messages:
            all_user_tokenisation_messages = []
            
            for user_context in user_contexts:
                user_user_id = user_context.get("user_id")
                user_client_id = user_context.get("client_id", "default")
                user_meeting_id = user_context.get("meeting_id")
                
                # Create copies of tokenisation messages with this user's context
                for base_msg in base_tokenisation_messages:
                    user_msg = base_msg.copy()
                    user_msg["user_id"] = user_user_id
                    user_msg["client_id"] = user_client_id
                    user_msg["meeting_id"] = user_meeting_id
                    all_user_tokenisation_messages.append(user_msg)
                
                logger.info(f"[AI-EXTRACTION] Created {len(base_tokenisation_messages)} tokenisation message(s) for user {user_user_id}")
            
            # Send all tokenisation messages
            if all_user_tokenisation_messages:
                logger.info(f"[AI-EXTRACTION] Sending {len(all_user_tokenisation_messages)} total tokenisation messages for {len(user_contexts)} user(s)")
                ai_service.send_tokenisation_messages(all_user_tokenisation_messages)
        
        # Send post-meeting emails if email summary was generated
        email_summary = extraction_results.get("email_summary")
        if email_summary and emailsummarisation_enabled:
            try:
                from shared.email_helpers import send_post_meeting_emails

                # Get meeting title
                meeting_title = "Your Meeting"
                try:
                    primary_meeting = meetings_container.read_item(
                        item=primary_meeting_id,
                        partition_key=primary_meeting_id
                    )
                    meeting_title = primary_meeting.get("meeting_title", "Your Meeting")
                except:
                    pass

                # Send emails to all participants
                participants = semantic_input.get("participants", [])
                logger.info(f"[AI-EXTRACTION] Sending post-meeting emails to {len(participants)} participant(s)")

                await send_post_meeting_emails(
                    meeting_id=primary_meeting_id,
                    participants=participants,
                    email_summary=email_summary,
                    meeting_title=meeting_title
                )

                logger.info(f"[AI-EXTRACTION] Post-meeting emails processed for bot {bot_id}")

            except Exception as e:
                logger.error(f"[AI-EXTRACTION] Failed to send post-meeting emails: {e}", exc_info=True)
                # Don't fail the whole extraction if email sending fails
        else:
            logger.info(f"[AI-EXTRACTION] Skipping post-meeting emails (email_summary={bool(email_summary)}, enabled={emailsummarisation_enabled})")

        log_structured(
            correlation_id=bot_id,
            event_type="ai_extraction_completed",
            data={
                "bot_id": bot_id,
                "user_count": len(user_contexts),
                "template_name": "Agent Builder Workflow",
                "agent_code": extraction_results.get("agent_code"),
                "participant_count": extraction_results.get("participant_count"),
                "tokenisation_messages_per_user": len(base_tokenisation_messages),
                "email_summary_generated": bool(email_summary),
                "emails_sent": emailsummarisation_enabled and bool(email_summary)
            }
        )

        logger.info(f"[AI-EXTRACTION] Completed for bot {bot_id}: {len(user_contexts)} user(s), {len(base_tokenisation_messages)} tokenisation msg(s) each")
        
    except Exception as e:
        logger.error(f"[AI-EXTRACTION] Failed: {e}", exc_info=True)
        
        # Log error to Cosmos if we have context
        try:
            log_error_sync(
                user_id=message_data.get("user_id") or (user_contexts[0].get("user_id") if user_contexts else "unknown"),
                client_id=message_data.get("client_id") or (user_contexts[0].get("client_id") if user_contexts else "default"),
                message=f"[RECALL] AI extraction failed with exception",
                correlation_id=message_data.get("bot_id", "unknown"),
                error=e,
                meeting_id=message_data.get("primary_meeting_id") or message_data.get("meeting_id", "unknown")
            )
        except:
            pass  # Don't fail if logging fails
        
        raise  # Will retry via Service Bus dead letter queue after max retries
