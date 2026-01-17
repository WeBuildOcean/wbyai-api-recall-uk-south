"""
HTTP Trigger: Schedule Bot for Calendar Event

POST /api/calendar/event/{event_id}/bot
Body:
{
    "user_id": "f01496a0-41a1-45a7-ae9e-770fa0da52cb",
    "client_id": "WebuildYourAI"
}

Manually schedule a bot for a specific calendar event (user-triggered from SPA)

CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting. The event_id from the route is the calendar_event_id from Recall.
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import recall_api_request, get_cosmos_container, log_structured, schedule_bot_with_dedup_handling
from shared.models import BotConfig

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_schedule_bot_for_event function triggered')
    
    event_id = req.route_params.get('event_id')
    
    if not event_id:
        return func.HttpResponse(
            json.dumps({"error": "event_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON body"}),
            status_code=400,
            mimetype="application/json"
        )
    
    user_id = req_body.get("user_id")
    client_id = req_body.get("client_id")
    
    if not user_id or not client_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id and client_id are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Get meeting from Cosmos DB
        # CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}"
        meetings_container = get_cosmos_container("recall-meetings")
        meeting_id = f"{user_id}_{event_id}"
        
        try:
            meeting = meetings_container.read_item(item=meeting_id, partition_key=meeting_id)
        except:
            return func.HttpResponse(
                json.dumps({"error": "Calendar event not found in meetings", "meeting_id": meeting_id}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Verify ownership (belt and suspenders - meeting_id already includes user_id)
        if meeting.get("user_id") != user_id or meeting.get("client_id") != client_id:
            return func.HttpResponse(
                json.dumps({"error": "Access denied"}),
                status_code=403,
                mimetype="application/json"
            )
        
        # Check if already scheduled
        if meeting.get("bot_scheduled"):
            return func.HttpResponse(
                json.dumps({
                    "message": "Bot already scheduled for this event",
                    "bot_id": meeting.get("bot_id"),
                    "meeting_id": meeting.get("meeting_id")
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # Build bot configuration
        default_config = BotConfig()
        
        # CRITICAL: Use meeting_url as deduplication_key to prevent duplicate bots
        # If multiple users attend same meeting, only ONE bot should be scheduled
        # meeting_url is unique per meeting regardless of how many users are invited
        meeting_url = meeting.get("meeting_url")
        deduplication_key = meeting_url if meeting_url else f"{user_id}_{event_id}"
        
        # Prepare V2 API payload (matches timer logic)
        bot_config_payload = {
            "deduplication_key": deduplication_key,
            "bot_config": {
                "bot_name": default_config.bot_name,
                "automatic_leave": default_config.automatic_leave,
                "recording_config": default_config.recording_config
            }
        }
        
        # Schedule bot via Recall V2 Calendar Events API
        # Uses dedup handling to gracefully handle case where another user already scheduled
        calendar_event_id = meeting.get("calendar_event_id", event_id)
        meeting_url = meeting.get("meeting_url")
        
        result = await schedule_bot_with_dedup_handling(
            calendar_event_id=calendar_event_id,
            meeting_url=meeting_url,
            user_id=user_id,
            bot_config_payload=bot_config_payload
        )
        
        bot_id = result["bot_id"]
        bot_start_time = result["bot_start_time"]
        was_existing = result["was_existing"]
        
        if was_existing:
            logger.info(f"Bot already existed for event {event_id}, linking to existing bot_id: {bot_id}")
        
        # Update meeting record - CRITICAL: Set bot_id at top level for easy querying
        meeting["bot_scheduled"] = True
        meeting["bot_id"] = bot_id  # Top-level field for webhook queries
        meeting["bot_status"] = "scheduled"
        meeting["status"] = "scheduled"
        meeting["recall_bots"] = [  # Array for additional metadata
            {
                "bot_id": bot_id,
                "start_time": bot_start_time,
                "deduplication_key": bot_config_payload["deduplication_key"],
                "meeting_url": meeting.get("meeting_url")
            }
        ]
        meeting["updated_at"] = datetime.utcnow().isoformat()
        
        meetings_container.upsert_item(meeting)
        
        log_structured(
            correlation_id=meeting["meeting_id"],
            event_type="bot_scheduled_manual" if not was_existing else "bot_linked_existing_manual",
            data={
                "bot_id": bot_id,
                "event_id": event_id,
                "user_id": user_id,
                "client_id": client_id,
                "was_existing": was_existing
            }
        )
        
        logger.info(f"Bot manually {'linked' if was_existing else 'scheduled'} for event {event_id}, bot_id: {bot_id}")
        
        return func.HttpResponse(
            json.dumps({
                "message": "Bot scheduled successfully" if not was_existing else "Linked to existing bot",
                "bot_id": bot_id,
                "meeting_id": meeting["meeting_id"],
                "event_id": event_id,
                "was_existing": was_existing
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to schedule bot for event: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
