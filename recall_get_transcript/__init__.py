"""
HTTP Trigger: Get Transcript

GET /api/recall/transcript/{meeting_id}
Returns the preprocessed transcript document from recall-preprocessed container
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
        # Retrieve preprocessed document from Cosmos DB
        preprocessed_container = get_cosmos_container("recall-preprocessed")
        
        try:
            preprocessed_doc = preprocessed_container.read_item(
                item=f"extraction_{meeting_id}",
                partition_key=meeting_id
            )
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
            "created_at": preprocessed_doc.get("created_at")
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
