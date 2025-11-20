"""
HTTP Trigger: Delete/Cancel Bot

DELETE /api/recall/bot/{bot_id}
Cancels a scheduled bot or stops an ongoing bot
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import recall_api_request, get_cosmos_container, log_structured

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_delete_bot function triggered')
    
    bot_id = req.route_params.get('bot_id')
    
    if not bot_id:
        return func.HttpResponse(
            json.dumps({"error": "bot_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Call Recall.ai Delete Bot API
        await recall_api_request(
            method="DELETE",
            endpoint=f"/api/v1/bot/{bot_id}"
        )
        
        # Update meeting record status
        meetings_container = get_cosmos_container("recall-meetings")
        query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
        meetings = list(meetings_container.query_items(query, enable_cross_partition_query=True))
        
        if meetings:
            meeting = meetings[0]
            meeting["status"] = "cancelled"
            meeting["updated_at"] = datetime.utcnow().isoformat()
            meetings_container.upsert_item(meeting)
            
            log_structured(
                correlation_id=meeting["meeting_id"],
                event_type="bot_deleted",
                data={
                    "bot_id": bot_id,
                    "user_email": meeting.get("user_email")
                }
            )
        
        return func.HttpResponse(
            json.dumps({"message": "Bot deleted successfully"}),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to delete bot: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
