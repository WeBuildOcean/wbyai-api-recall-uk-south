"""
HTTP Trigger: Disconnect User's Calendar

DELETE /api/calendar/disconnect?user_id={email}&client_id={client_id}&calendar_id={calendar_id}

Disconnects a specific calendar and removes the associated record in Cosmos.
Supports multiple calendars per user (Google + Microsoft).
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import recall_api_request, get_cosmos_container, log_structured

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_calendar_disconnect function triggered')
    
    user_id = req.params.get('user_id')
    client_id = req.params.get('client_id')
    calendar_id = req.params.get('calendar_id')
    
    if not user_id or not client_id or not calendar_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id, client_id, and calendar_id query parameters are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        users_container = get_cosmos_container("recall-users")
        
        # Find the calendar record by calendar_id
        query = f"SELECT * FROM c WHERE c.user_id = '{user_id}' AND c.client_id = '{client_id}' AND c.calendar_id = '{calendar_id}'"
        calendar_records = list(users_container.query_items(query, enable_cross_partition_query=True))
        
        if not calendar_records:
            return func.HttpResponse(
                json.dumps({"error": "Calendar not found or access denied"}),
                status_code=404,
                mimetype="application/json"
            )
        
        calendar_record = calendar_records[0]
        calendar_record_id = calendar_record.get("id")
        calendar_provider = calendar_record.get("calendar_provider")
        
        # Call Recall.ai Delete Calendar API (V2)
        try:
            await recall_api_request(
                method="DELETE",
                endpoint=f"/api/v2/calendars/{calendar_id}/"
            )
            logger.info(f"Calendar {calendar_id} deleted from Recall.ai V2 API")
        except Exception as e:
            logger.error(f"Failed to delete calendar from Recall.ai: {e}")
            # Continue with local cleanup even if Recall API fails
        
        # Delete the calendar record from Cosmos DB
        try:
            users_container.delete_item(
                item=calendar_record_id,
                partition_key=user_id
            )
            logger.info(f"Calendar record {calendar_record_id} deleted from Cosmos DB")
        except Exception as e:
            logger.error(f"Failed to delete calendar record from Cosmos: {e}")
            return func.HttpResponse(
                json.dumps({"error": f"Failed to delete calendar record: {str(e)}"}),
                status_code=500,
                mimetype="application/json"
            )
        
        # Delete associated meeting records (clean removal instead of marking as cancelled)
        meetings_container = get_cosmos_container("recall-meetings")
        query = f"SELECT * FROM c WHERE c.calendar_id = '{calendar_id}' AND c.user_id = '{user_id}' AND c.client_id = '{client_id}'"
        meetings = list(meetings_container.query_items(query, enable_cross_partition_query=True))
        
        deleted_meetings = 0
        for meeting in meetings:
            # Delete meeting records that haven't had a bot scheduled yet
            # If user reconnects calendar later, fresh records will be synced from Recall
            if not meeting.get("bot_scheduled"):
                try:
                    meetings_container.delete_item(
                        item=meeting["id"],
                        partition_key=meeting["meeting_id"]
                    )
                    deleted_meetings += 1
                    logger.info(f"Deleted meeting record: {meeting['id']}")
                except Exception as e:
                    logger.error(f"Failed to delete meeting {meeting['id']}: {e}")
        
        log_structured(
            correlation_id=user_id,
            event_type="calendar_disconnected",
            data={
                "calendar_id": calendar_id,
                "calendar_provider": calendar_provider,
                "calendar_record_id": calendar_record_id,
                "client_id": client_id,
                "meetings_deleted": deleted_meetings
            }
        )
        
        logger.info(f"Calendar {calendar_id} disconnected for user {user_id}, {deleted_meetings} meeting records deleted")
        
        return func.HttpResponse(
            json.dumps({
                "message": "Calendar disconnected successfully",
                "calendar_id": calendar_id,
                "calendar_provider": calendar_provider,
                "meetings_deleted": deleted_meetings
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to disconnect calendar: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
