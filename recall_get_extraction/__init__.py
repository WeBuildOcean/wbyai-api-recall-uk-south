"""
HTTP Trigger: Get AI Extraction

GET /api/recall/extraction/{meeting_id}
Returns the AI extraction document from recall-extractions container

Each user now has their own extraction document keyed by their meeting_id,
allowing proper client_id filtering for SPA access in joint meeting scenarios.

CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting. Each user has their own extraction document with id "extraction_{meeting_id}".
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('[RECALL] recall_get_extraction function triggered')
    
    meeting_id = req.route_params.get('meeting_id')
    
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Get extraction document directly by meeting_id
        # Each user has their own extraction document: extraction_{meeting_id}
        extractions_container = get_cosmos_container("recall-extractions")
        extraction_id = f"extraction_{meeting_id}"
        
        try:
            extraction_doc = extractions_container.read_item(
                item=extraction_id,
                partition_key=meeting_id
            )
            logger.info(f"[RECALL] Retrieved extraction for meeting_id: {meeting_id}")
        except Exception as e:
            # Fallback: Try querying by bot_id for backward compatibility
            logger.warning(f"[RECALL] Direct lookup failed for {extraction_id}, trying bot_id query")
            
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
            
            # Query extractions container by bot_id (legacy support)
            query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
            
            results = list(extractions_container.query_items(
                query=query,
                enable_cross_partition_query=True
            ))
            
            if not results:
                logger.error(f"[RECALL] Extraction not found for bot_id: {bot_id}")
                return func.HttpResponse(
                    json.dumps({"error": "Extraction not found"}),
                    status_code=404,
                    mimetype="application/json"
                )
            
            extraction_doc = results[0]
            logger.info(f"[RECALL] Retrieved extraction via bot_id fallback: {bot_id}")
        
        # Build response payload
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
        logger.error(f"[RECALL] Failed to retrieve extraction: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
