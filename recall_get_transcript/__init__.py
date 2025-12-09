"""
HTTP Trigger: Get Transcript

GET /api/recall/transcript/{meeting_id}
Returns the preprocessed transcript document from recall-preprocessed container
Handles shared transcripts for multi-user meetings
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_get_transcript function triggered')
    
    meeting_id = req.route_params.get('meeting_id')
    
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # First, get the meeting record to find the shared_transcript_id
        meetings_container = get_cosmos_container("recall-meetings")
        
        try:
            meeting = meetings_container.read_item(item=meeting_id, partition_key=meeting_id)
        except Exception:
            return func.HttpResponse(
                json.dumps({"error": "Meeting not found"}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Check if meeting has shared_transcript_id (new multi-user meetings)
        # Otherwise fall back to bot_id for shared transcript lookup
        shared_transcript_id = meeting.get("shared_transcript_id")
        bot_id = meeting.get("bot_id")
        
        if not shared_transcript_id and bot_id:
            # Legacy: try bot_id-based transcript ID
            shared_transcript_id = f"transcript_{bot_id}"
            logger.info(f"Using bot_id-based transcript ID: {shared_transcript_id}")
        elif not shared_transcript_id:
            # Very old: try meeting_id-based transcript ID (legacy)
            shared_transcript_id = f"extraction_{meeting_id}"
            logger.info(f"Using legacy meeting_id-based transcript ID: {shared_transcript_id}")
        
        # Retrieve preprocessed document from Cosmos DB using shared transcript ID
        preprocessed_container = get_cosmos_container("recall-preprocessed")
        
        try:
            # Try with the determined shared_transcript_id
            preprocessed_doc = preprocessed_container.read_item(
                item=shared_transcript_id,
                partition_key=bot_id if bot_id else meeting_id
            )
        except Exception:
            # Fallback: try legacy meeting-specific extraction ID
            try:
                preprocessed_doc = preprocessed_container.read_item(
                    item=f"extraction_{meeting_id}",
                    partition_key=meeting_id
                )
                logger.info(f"Retrieved legacy transcript for meeting {meeting_id}")
            except Exception:
                return func.HttpResponse(
                    json.dumps({"error": "Transcript not found"}),
                    status_code=404,
                    mimetype="application/json"
                )
        
        # Build response payload matching exact format
        response_payload = {
            "id": preprocessed_doc.get("id"),
            "meeting_id": preprocessed_doc.get("meeting_id"),
            "bot_id": preprocessed_doc.get("bot_id"),
            "user_id": preprocessed_doc.get("user_id"),
            "client_id": preprocessed_doc.get("client_id"),
            "semantic_input": preprocessed_doc.get("semantic_input", {}),
            "created_at": preprocessed_doc.get("created_at"),
            "shared_transcript_id": shared_transcript_id  # Include for client reference
        }
        
        return func.HttpResponse(
            json.dumps(response_payload),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to retrieve transcript: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
