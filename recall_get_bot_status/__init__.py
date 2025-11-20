"""
HTTP Trigger: Get Bot Status

GET /api/recall/bot/{bot_id}/status
Returns current status of a bot (scheduled, in_meeting, done, etc.)
"""

import azure.functions as func
import json
import logging
from shared.utils import recall_api_request

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_get_bot_status function triggered')
    
    bot_id = req.route_params.get('bot_id')
    
    if not bot_id:
        return func.HttpResponse(
            json.dumps({"error": "bot_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Call Recall.ai Retrieve Bot API
        bot_details = await recall_api_request(
            method="GET",
            endpoint=f"/api/v1/bot/{bot_id}"
        )
        
        # Extract relevant status information
        status_info = {
            "bot_id": bot_id,
            "status": bot_details.get("status"),
            "meeting_url": bot_details.get("meeting_url"),
            "join_at": bot_details.get("join_at"),
            "status_changes": bot_details.get("status_changes", []),
            "recording_ready": bot_details.get("status") == "done",
            "transcript_available": bot_details.get("status") == "done"
        }
        
        return func.HttpResponse(
            json.dumps(status_info),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to get bot status: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
