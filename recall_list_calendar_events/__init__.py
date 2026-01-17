"""
HTTP Trigger: List Calendar Events

GET /api/calendar/events?user_id=f01496a0-...&client_id=default&calendar_provider=microsoft_outlook

Returns upcoming calendar events from Recall.ai calendar integration.
Now supports querying specific calendar by provider (google_calendar or microsoft_outlook).

The meeting_id returned is in format "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting.
"""

import azure.functions as func
import json
import logging

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_list_calendar_events function triggered')
    
    user_id = req.params.get('user_id')
    client_id = req.params.get('client_id')
    calendar_provider = req.params.get('calendar_provider')  # Optional: google_calendar or microsoft_outlook
    
    if not user_id or not client_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id and client_id query parameters are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container, recall_api_request
        
        container = get_cosmos_container("recall-users")
        
        # If calendar_provider specified, query specific calendar
        if calendar_provider:
            provider_prefix = "google" if calendar_provider == "google_calendar" else "microsoft"
            calendar_record_id = f"{provider_prefix}_{user_id}"
            
            try:
                calendar_doc = container.read_item(item=calendar_record_id, partition_key=user_id)
            except:
                return func.HttpResponse(
                    json.dumps({"error": f"Calendar not connected for provider: {calendar_provider}"}),
                    status_code=404,
                    mimetype="application/json"
                )
            
            calendar_ids = [calendar_doc.get("calendar_id")]
        
        else:
            # Query all calendars for this user
            query = f"""
            SELECT * FROM c 
            WHERE c.user_id = '{user_id}' 
            AND c.client_id = '{client_id}'
            AND c.calendar_connected = true
            AND (c.id = 'google_{user_id}' OR c.id = 'microsoft_{user_id}')
            """
            
            calendar_docs = list(container.query_items(query=query, enable_cross_partition_query=True))
            
            if not calendar_docs:
                return func.HttpResponse(
                    json.dumps({"error": "No calendars connected for this user"}),
                    status_code=404,
                    mimetype="application/json"
                )
            
            calendar_ids = [doc.get("calendar_id") for doc in calendar_docs if doc.get("calendar_id")]
        
        # Fetch events from all connected calendars
        all_events = []
        
        for calendar_id in calendar_ids:
            # Fetch calendar events from Recall.ai V2 API
            events_response = await recall_api_request(
                method="GET",
                endpoint="/api/v2/calendar-events/",
                params={"calendar_id": calendar_id}
            )
            
            events = events_response.get("results", [])
            all_events.extend(events)
        
        # Enrich events with bot scheduling status from Cosmos DB
        meetings_container = get_cosmos_container("recall-meetings")
        
        enriched_events = []
        for event in all_events:
            event_id = event.get("id")
            
            # Check if bot is scheduled for this event in our Cosmos DB
            query = f"SELECT * FROM c WHERE c.calendar_event_id = '{event_id}' AND c.user_id = '{user_id}' AND c.client_id = '{client_id}'"
            meetings = list(meetings_container.query_items(query=query, enable_cross_partition_query=True))
            
            bot_scheduled = len(meetings) > 0
            meeting_id = meetings[0].get("meeting_id") if meetings else None
            bot_status = meetings[0].get("bot_status") if meetings else None
            
            # Get bot info from Recall's response (shows if bot is scheduled via Recall's managed scheduling)
            recall_bots = event.get("bots", [])
            recall_bot_scheduled = len(recall_bots) > 0
            recall_bot_id = recall_bots[0].get("bot_id") if recall_bots else None
            
            # Parse V2 event structure
            enriched_events.append({
                "event_id": event_id,
                "calendar_id": event.get("calendar_id"),
                "start_time": event.get("start_time"),
                "end_time": event.get("end_time"),
                "platform": event.get("platform"),
                "platform_id": event.get("platform_id"),
                "meeting_platform": event.get("meeting_platform"),
                "meeting_url": event.get("meeting_url"),
                "ical_uid": event.get("ical_uid"),
                "is_deleted": event.get("is_deleted", False),
                "created_at": event.get("created_at"),
                "updated_at": event.get("updated_at"),
                "bot_scheduled": bot_scheduled or recall_bot_scheduled,
                "bot_status": bot_status,
                "meeting_id": meeting_id,
                "recall_bots": recall_bots
            })
        
        logger.info(f"Retrieved {len(enriched_events)} events for user {user_id} across {len(calendar_ids)} calendar(s)")
        
        return func.HttpResponse(
            json.dumps({
                "events": enriched_events,
                "count": len(enriched_events),
                "calendar_ids": calendar_ids
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to list calendar events: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
