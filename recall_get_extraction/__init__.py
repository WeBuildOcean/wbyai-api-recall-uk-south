"""
HTTP Trigger: Get AI Extraction

GET /api/recall/extraction/{meeting_id}
Returns the AI extraction document from recall-extractions container
Handles shared extractions for multi-user meetings
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_get_extraction function triggered')
    
    meeting_id = req.route_params.get('meeting_id')
    
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # First, get the meeting record to find the bot_id for shared extraction lookup
        meetings_container = get_cosmos_container("recall-meetings")
        
        try:
            meeting = meetings_container.read_item(item=meeting_id, partition_key=meeting_id)
        except Exception:
            return func.HttpResponse(
                json.dumps({"error": "Meeting not found"}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Get bot_id to find shared extraction (one extraction per bot, shared by all users)
        bot_id = meeting.get("bot_id")
        
        if not bot_id:
            return func.HttpResponse(
                json.dumps({"error": "Meeting has no associated bot_id"}),
                status_code=400,
                mimetype="application/json"
            )
        
        # Retrieve AI extraction from Cosmos DB using bot_id
        extractions_container = get_cosmos_container("recall-extractions")
        
        try:
            # Try bot_id-based extraction ID (shared across all users in meeting)
            extraction_doc = extractions_container.read_item(
                item=f"extraction_{bot_id}",
                partition_key=bot_id
            )
            logger.info(f"Retrieved shared extraction for bot {bot_id}")
        except Exception:
            # Fallback: try legacy meeting-specific extraction ID
            try:
                extraction_doc = extractions_container.read_item(
                    item=f"extraction_{meeting_id}",
                    partition_key=meeting_id
                )
                logger.info(f"Retrieved legacy extraction for meeting {meeting_id}")
            except Exception:
                return func.HttpResponse(
                    json.dumps({"error": "Extraction not found"}),
                    status_code=404,
                    mimetype="application/json"
                )
        
        # Build response payload matching exact format
        response_payload = {
            "id": extraction_doc.get("id"),
            "meeting_id": extraction_doc.get("meeting_id"),
            "bot_id": extraction_doc.get("bot_id"),
            "user_id": extraction_doc.get("user_id"),
            "client_id": extraction_doc.get("client_id"),
            "extraction_results": extraction_doc.get("extraction_results", {}),
            "template_id": extraction_doc.get("template_id"),
            "template_name": extraction_doc.get("template_name"),
            "created_at": extraction_doc.get("created_at")
        }
        
        return func.HttpResponse(
            json.dumps(response_payload),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to retrieve extraction: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
