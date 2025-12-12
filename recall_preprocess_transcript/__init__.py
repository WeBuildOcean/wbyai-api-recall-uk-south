"""
Service Bus Queue Trigger: Preprocess Transcript

Triggered by messages in recall-preprocessing queue
Performs ETL on raw transcript data to extract consolidated semantic schema
Reduces data bulk for downstream AI extraction (50% reduction by eliminating duplicate behavioral schema)

Consolidated schema now includes:
- speaker name and email
- text content
- timestamp_start
- timestamp_end
- participant information with roles

Participant Matching:
- Participants are matched by EMAIL ADDRESS first (primary key)
- Falls back to name matching only if email is unavailable
- Handles disconnect/reconnect scenarios where same email appears with different display names
- Prevents duplicate participant entries from connection issues

Name Unification:
- Uses LONGEST name variant encountered for each email address
- Example: "Ocean" + "Ocean Crawley" → all transcript entries become "Ocean Crawley"
- Prevents LLM from treating name variants as separate participants during AI extraction
- Eliminates issues like "Ocean (incl. Ocean Cawley)" in downstream processing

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
from typing import List, Dict, Any, Optional
from shared.utils import get_cosmos_container, log_structured
from shared.application_logging_sync import log_info_sync, log_warning_sync, log_error_sync

logger = logging.getLogger(__name__)


async def main(msg: func.ServiceBusMessage):
    logger.info('recall_preprocess_transcript triggered')
    
    try:
        # Parse message
        message_body = msg.get_body().decode('utf-8')
        message_data = json.loads(message_body)
        
        meeting_id = message_data.get("meeting_id")
        bot_id = message_data.get("bot_id")
        user_id = message_data.get("user_id")
        client_id = message_data.get("client_id")
        transcript_id = message_data.get("transcript_id")
        
        logger.info(f"Preprocessing transcript for meeting {meeting_id}, user {user_id}")
        
        # Get raw transcript from Cosmos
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
        
        # Extract consolidated semantic schema (includes timestamp_end and email)
        semantic_input = extract_semantic_schema(meeting_id, transcript_data)
        
        # Store preprocessed document in recall-preprocessed container
        preprocessed_container = get_cosmos_container("recall-preprocessed")
        preprocessed_doc = {
            "id": f"extraction_{meeting_id}",
            "meeting_id": meeting_id,
            "bot_id": bot_id,
            "user_id": user_id,
            "client_id": client_id,
            "semantic_input": semantic_input,
            "created_at": datetime.utcnow().isoformat()
        }
        preprocessed_container.upsert_item(preprocessed_doc)
        
        logger.info(f"Preprocessed transcript stored for meeting {meeting_id}")
        
        # Log preprocessing success to Cosmos
        log_info_sync(
            user_id=user_id,
            client_id=client_id,
            message=f"[RECALL] Transcript preprocessing completed",
            correlation_id=bot_id,
            meeting_id=meeting_id,
            semantic_speakers=len(semantic_input.get("participants", [])),
            semantic_turns=len(semantic_input.get("transcript", []))
        )
        
        log_structured(
            correlation_id=meeting_id,
            event_type="transcript_preprocessed",
            data={
                "meeting_id": meeting_id,
                "bot_id": bot_id,
                "user_id": user_id,
                "semantic_speakers": len(semantic_input.get("participants", [])),
                "semantic_turns": len(semantic_input.get("transcript", []))
            }
        )
        
        # Queue to recall-extraction for AI processing
        try:
            from azure.servicebus.aio import ServiceBusClient
            from azure.servicebus import ServiceBusMessage
            from shared.utils import get_secret
            
            service_bus_conn = get_secret("SERVICE-BUS-CONN")
            queue_name = "recall-extraction"
            
            # Create message for AI extraction
            extraction_message_body = {
                "meeting_id": meeting_id,
                "bot_id": bot_id,
                "user_id": user_id,
                "client_id": client_id,
                "preprocessed_id": f"extraction_{meeting_id}"
            }
            
            async with ServiceBusClient.from_connection_string(service_bus_conn) as client:
                sender = client.get_queue_sender(queue_name=queue_name)
                async with sender:
                    message = ServiceBusMessage(json.dumps(extraction_message_body))
                    await sender.send_messages(message)
                    logger.info(f"AI extraction queued for meeting {meeting_id}")
                    
                    # Log extraction queue success to Cosmos
                    log_info_sync(
                        user_id=user_id,
                        client_id=client_id,
                        message=f"[RECALL] AI extraction queued successfully",
                        correlation_id=bot_id,
                        meeting_id=meeting_id
                    )
            
        except Exception as e:
            logger.error(f"Failed to queue AI extraction: {e}")
            
            # Log error to Cosmos
            log_error_sync(
                user_id=user_id,
                client_id=client_id,
                message=f"[RECALL] Failed to queue AI extraction",
                correlation_id=bot_id,
                error=e,
                meeting_id=meeting_id
            )
            
            raise  # Retry preprocessing if we can't queue extraction
        
        logger.info(f"Preprocessing completed successfully for meeting {meeting_id}")
        
    except Exception as e:
        logger.error(f"Preprocessing failed: {e}", exc_info=True)
        
        # Log critical error to Cosmos if we have context
        try:
            log_error_sync(
                user_id=message_data.get("user_id", "unknown"),
                client_id=message_data.get("client_id", "default"),
                message=f"[RECALL] Preprocessing failed with exception",
                correlation_id=message_data.get("bot_id", "unknown"),
                error=e,
                meeting_id=message_data.get("meeting_id", "unknown")
            )
        except:
            pass  # Don't fail if logging fails
        
        raise  # Will retry via Service Bus dead letter queue after max retries


def extract_semantic_schema(meeting_id: str, transcript_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Extract consolidated semantic schema from raw transcript
    
    Schema (now includes timestamp_start, timestamp_end and email):
    {
      "meeting_id": "",
      "transcript": [
        {
          "speaker": "",
          "email": "",
          "text": "",
          "timestamp_start": "",
          "timestamp_end": ""
        }
      ],
      "participants": [
        {
          "name": "",
          "email": "",
          "role": ""
        }
      ]
    }
    
    Participants are matched by email address (with fallback to name if email unavailable).
    This handles cases where users disconnect/reconnect with different display names.
    
    Name unification: Uses LONGEST name variant encountered for each email.
    Example: "Ocean" + "Ocean Crawley" → all entries become "Ocean Crawley"
    This prevents LLM from treating name variants as separate participants.
    
    Args:
        meeting_id: Meeting identifier
        transcript_data: Raw transcript data from Recall.ai
    
    Returns:
        Semantic schema dict with timestamp_start, timestamp_end and email
    """
    transcript_turns = []
    participants_map = {}  # Track unique participants by email
    
    # FIRST PASS: Build participants map with longest name variants
    for turn in transcript_data:
        participant = turn.get("participant", {})
        words = turn.get("words", [])
        
        if not words:
            continue
        
        # Extract speaker information
        speaker_name = participant.get("name", "Unknown")
        speaker_email = participant.get("email", "")
        is_host = participant.get("is_host", False)
        
        # Determine role
        role = "Host" if is_host else "Participant"
        
        # Extract platform-specific role if available
        extra_data = participant.get("extra_data", {})
        if "microsoft_teams" in extra_data:
            teams_data = extra_data["microsoft_teams"]
            meeting_role = teams_data.get("meeting_role", "")
            if meeting_role:
                role = meeting_role.title()
        
        # CRITICAL: Match participants by email first, fallback to name
        # This handles disconnect/reconnect scenarios with different display names
        if speaker_email:
            participant_key = speaker_email
        else:
            # If no email, use name (less reliable but necessary fallback)
            participant_key = speaker_name
        
        # Track participant - use LONGEST name variant for consistency
        # This unifies "Ocean" and "Ocean Crawley" as "Ocean Crawley"
        # Prevents LLM from treating them as separate participants in extraction
        if participant_key not in participants_map:
            participants_map[participant_key] = {
                "name": speaker_name,
                "email": speaker_email,
                "role": role
            }
        else:
            # Update to longest name variant (most complete version)
            # Keep the first role encountered
            existing_name = participants_map[participant_key]["name"]
            if len(speaker_name) > len(existing_name):
                participants_map[participant_key]["name"] = speaker_name
    
    # SECOND PASS: Build transcript turns with unified names from participants map
    for turn in transcript_data:
        participant = turn.get("participant", {})
        words = turn.get("words", [])
        
        if not words:
            continue
        
        # Extract speaker information
        speaker_name = participant.get("name", "Unknown")
        speaker_email = participant.get("email", "")
        
        # Determine participant key (same logic as first pass)
        if speaker_email:
            participant_key = speaker_email
        else:
            participant_key = speaker_name
        
        # Use UNIFIED name from participants map (longest variant)
        unified_name = participants_map[participant_key]["name"]
        
        # Concatenate all words into text
        text = " ".join([w.get("text", "") for w in words])
        
        # Extract start and end timestamps from first and last words
        timestamp_start = ""
        timestamp_end = ""
        
        if words:
            first_word = words[0]
            last_word = words[-1]
            
            # Start timestamp
            start_ts = first_word.get("start_timestamp", {})
            timestamp_start = start_ts.get("absolute", "") or str(start_ts.get("relative", ""))
            
            # End timestamp
            end_ts = last_word.get("end_timestamp", {})
            timestamp_end = end_ts.get("absolute", "") or str(end_ts.get("relative", ""))
        
        transcript_turns.append({
            "speaker": unified_name,  # Use unified name, not original
            "email": speaker_email,
            "text": text,
            "timestamp_start": timestamp_start,
            "timestamp_end": timestamp_end
        })
    
    return {
        "meeting_id": meeting_id,
        "transcript": transcript_turns,
        "participants": list(participants_map.values())
    }

