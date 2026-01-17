"""
HTTP Trigger: Remove Bot from Calendar Event

DELETE /api/recall/calendar/event/{event_id}/bot?user_id=f01496a0-...

NOTE: user_email parameter is deprecated, use user_id instead.
Both are supported for backward compatibility.

CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting. The event_id from the route is the calendar_event_id from Recall.
"""

import azure.functions as func
import json
import logging

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_remove_bot_from_event function triggered')
    
    event_id = req.route_params.get('event_id')
    # Support both user_id (preferred) and user_email (deprecated) for backward compatibility
    user_id = req.params.get('user_id') or req.params.get('user_email')
    
    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id query parameter is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    if not event_id:
        return func.HttpResponse(
            json.dumps({"error": "event_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import recall_api_request, get_cosmos_container, log_structured
        from azure.cosmos.exceptions import CosmosResourceNotFoundError
        
        # Get user's calendar_id from Cosmos DB
        users_container = get_cosmos_container("recall-users")
        
        try:
            user_record = users_container.read_item(
                item=user_id,
                partition_key=user_id
            )
            calendar_id = user_record.get("calendar_id")
            
            if not calendar_id:
                return func.HttpResponse(
                    json.dumps({
                        "error": "Calendar not connected",
                        "error_code": "CALENDAR_NOT_CONNECTED"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )
                
        except CosmosResourceNotFoundError:
            return func.HttpResponse(
                json.dumps({
                    "error": "User not found",
                    "error_code": "USER_NOT_FOUND"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # Call Recall.ai API to remove bot from calendar event (V2)
        await recall_api_request(
            method="DELETE",
            endpoint=f"/api/v2/calendar-events/{event_id}/bots/"
        )
        
        # Update meeting record status in Cosmos DB
        # CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}"
        meetings_container = get_cosmos_container("recall-meetings")
        meeting_id = f"{user_id}_{event_id}"
        
        try:
            meeting = meetings_container.read_item(item=meeting_id, partition_key=meeting_id)
            meeting['status'] = 'cancelled'
            meeting['bot_scheduled'] = False
            meeting['bot_id'] = None
            meeting['bot_status'] = 'cancelled'
            meetings_container.upsert_item(meeting)
            logger.info(f"Meeting {meeting_id} marked as cancelled")
        except CosmosResourceNotFoundError:
            logger.warning(f"Meeting {meeting_id} not found in Cosmos DB")
        
        log_structured(
            correlation_id=event_id,
            event_type="bot_removed_from_event",
            data={
                "event_id": event_id,
                "user_id": user_id,
                "meeting_id": meeting_id
            }
        )
        
        logger.info(f"Bot removed from calendar event: {event_id}")
        
        return func.HttpResponse(
            json.dumps({
                "message": "Bot removed from calendar event",
                "event_id": event_id
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to remove bot from event: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
