"""
HTTP Trigger: Schedule Bot for Calendar Event

POST /api/calendar/event/{event_id}/bot
Body:
{
    "user_id": "user@example.com",
    "client_id": "WebuildYourAI"
}

Manually schedule a bot for a specific calendar event (user-triggered from SPA)
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import recall_api_request, get_cosmos_container, log_structured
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
        meetings_container = get_cosmos_container("recall-meetings")
        
        try:
            meeting = meetings_container.read_item(item=event_id, partition_key=event_id)
        except:
            return func.HttpResponse(
                json.dumps({"error": "Calendar event not found in meetings"}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Verify ownership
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
        
        # Call Recall.ai Schedule Bot for Event API
        response = await recall_api_request(
            method="POST",
            endpoint=f"/api/v2/calendar-events/{event_id}/bot/",
            json_data=bot_config_payload
        )
        
        # Extract bot details from response
        bot_data = response.get("bot", {})
        bot_id = bot_data.get("id")
        bot_start_time = response.get("start_time")
        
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
            event_type="bot_scheduled_manual",
            data={
                "bot_id": bot_id,
                "event_id": event_id,
                "user_id": user_id,
                "client_id": client_id
            }
        )
        
        logger.info(f"Bot manually scheduled for event {event_id}, bot_id: {bot_id}")
        
        return func.HttpResponse(
            json.dumps({
                "message": "Bot scheduled successfully",
                "bot_id": bot_id,
                "meeting_id": meeting["meeting_id"],
                "event_id": event_id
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
