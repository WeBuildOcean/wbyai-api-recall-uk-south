"""
HTTP Trigger: Get Transcript

GET /api/recall/transcript/{meeting_id}
Returns the preprocessed transcript document from recall-preprocessed container
Uses bot_id for shared transcript lookup
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('[RECALL] recall_get_transcript function triggered')
    
    meeting_id = req.route_params.get('meeting_id')
    
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Get the meeting record to retrieve bot_id
        meetings_container = get_cosmos_container("recall-meetings")
        
        try:
            meeting = meetings_container.read_item(item=meeting_id, partition_key=meeting_id)
        except Exception as e:
            logger.error(f"[RECALL] Meeting not found: {meeting_id}")
            return func.HttpResponse(
                json.dumps({"error": "Meeting not found"}),
                status_code=404,
                mimetype="application/json"
            )
        
        bot_id = meeting.get("bot_id")
        
        if not bot_id:
            logger.error(f"[RECALL] Meeting {meeting_id} has no bot_id")
            return func.HttpResponse(
                json.dumps({"error": "Meeting has no associated bot"}),
                status_code=400,
                mimetype="application/json"
            )
        
        # Query preprocessed container by bot_id
        preprocessed_container = get_cosmos_container("recall-preprocessed")
        
        query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
        
        results = list(preprocessed_container.query_items(
            query=query,
            enable_cross_partition_query=True
        ))
        
        if not results:
            logger.error(f"[RECALL] Transcript not found for bot_id: {bot_id}")
            return func.HttpResponse(
                json.dumps({"error": "Transcript not found"}),
                status_code=404,
                mimetype="application/json"
            )
        
        preprocessed_doc = results[0]
        logger.info(f"[RECALL] Retrieved transcript for bot_id: {bot_id}")
        
        # Build response payload
        response_payload = {
            "id": preprocessed_doc.get("id"),
            "meeting_id": preprocessed_doc.get("meeting_id"),
            "bot_id": preprocessed_doc.get("bot_id"),
            "user_id": preprocessed_doc.get("user_id"),
            "client_id": preprocessed_doc.get("client_id"),
            "semantic_input": preprocessed_doc.get("semantic_input", {}),
            "created_at": preprocessed_doc.get("created_at")
        }
        
        return func.HttpResponse(
            json.dumps(response_payload),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"[RECALL] Failed to retrieve transcript: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
