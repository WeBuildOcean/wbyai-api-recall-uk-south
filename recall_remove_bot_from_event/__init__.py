"""
HTTP Trigger: Remove Bot from Calendar Event

DELETE /api/recall/calendar/event/{event_id}/bot?user_email=user@example.com
"""

import azure.functions as func
import json
import logging

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_remove_bot_from_event function triggered')
    
    event_id = req.route_params.get('event_id')
    user_email = req.params.get('user_email')
    
    if not user_email:
        return func.HttpResponse(
            json.dumps({"error": "user_email query parameter is required"}),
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
                item=user_email,
                partition_key=user_email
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
        
        # Update meeting record status in Cosmos DB (if exists)
        meetings_container = get_cosmos_container("recall-meetings")
        
        # Query for meeting with this calendar_event_id
        query = "SELECT * FROM c WHERE c.calendar_event_id = @event_id AND c.user_email = @user_email"
        items = list(meetings_container.query_items(
            query=query,
            parameters=[
                {"name": "@event_id", "value": event_id},
                {"name": "@user_email", "value": user_email}
            ],
            enable_cross_partition_query=True
        ))
        
        if items:
            meeting = items[0]
            meeting['status'] = 'cancelled'
            meetings_container.upsert_item(meeting)
        
        log_structured(
            correlation_id=event_id,
            event_type="bot_removed_from_event",
            data={
                "event_id": event_id,
                "user_email": user_email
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
