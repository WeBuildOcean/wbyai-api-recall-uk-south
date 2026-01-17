"""
Timer Trigger: Schedule Bots for Upcoming Meetings

Runs every 5 minutes to schedule Recall.ai bots for meetings that need transcription.

Logic:
1. Query recall-meetings for events with bot_scheduled = false and meeting_url exists
2. For events starting within 24 hours, schedule bot via: POST /api/v2/calendar-events/{id}/bot/
3. Update meeting record with bot_scheduled = true and bot details

This ensures bots join meetings on time without requiring manual intervention.

CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting. The calendar_event_id field is used for Recall API calls.
Bot deduplication uses meeting_url to ensure only ONE bot joins regardless of how many users.
"""

import azure.functions as func
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any
from shared.utils import (
    recall_api_request,
    get_cosmos_container,
    log_structured,
    schedule_bot_with_dedup_handling
)
from shared.models import BotConfig

logger = logging.getLogger(__name__)


async def main(mytimer: func.TimerRequest) -> None:
    logger.info('recall_schedule_upcoming_bots timer trigger started')
    
    if mytimer.past_due:
        logger.warning('Timer is running late')
    
    try:
        meetings_container = get_cosmos_container("recall-meetings")
        
        # Calculate time window: now to 24 hours from now
        now = datetime.now(timezone.utc)
        window_end = now + timedelta(hours=24)
        
        # Query meetings that need bot scheduling
        # bot_scheduled = false, has meeting_url, starts within 24 hours, not deleted
        query = f"""
        SELECT * FROM c 
        WHERE c.bot_scheduled = false
        AND IS_DEFINED(c.meeting_url)
        AND c.meeting_url != null
        AND c.scheduled_start >= '{now.isoformat()}'
        AND c.scheduled_start <= '{window_end.isoformat()}'
        AND c.is_deleted = false
        """
        
        upcoming_meetings = list(meetings_container.query_items(
            query,
            enable_cross_partition_query=True
        ))
        
        logger.info(f"Found {len(upcoming_meetings)} meetings needing bot scheduling")
        
        schedule_results = {
            "meetings_processed": 0,
            "bots_scheduled": 0,
            "errors": 0
        }
        
        for meeting in upcoming_meetings:
            try:
                await schedule_bot_for_meeting(meeting, meetings_container, schedule_results)
            except Exception as e:
                logger.error(f"Failed to schedule bot for meeting {meeting.get('meeting_id')}: {e}")
                schedule_results["errors"] += 1
                continue
        
        logger.info(f"Bot scheduling completed: {schedule_results}")
        
        # Log to Cosmos
        log_structured(
            correlation_id=f"bot_scheduling_{now.isoformat()}",
            event_type="bot_scheduling_completed",
            data=schedule_results
        )
        
    except Exception as e:
        logger.error(f"Bot scheduling timer failed: {e}", exc_info=True)


async def schedule_bot_for_meeting(
    meeting: Dict[str, Any],
    meetings_container,
    schedule_results: Dict[str, int]
) -> None:
    """
    Schedule a bot for a specific meeting via Recall.ai V2 API
    
    Args:
        meeting: Meeting document from recall-meetings
        meetings_container: Cosmos container reference
        schedule_results: Stats dict to update
    """
    meeting_id = meeting.get("meeting_id")
    calendar_event_id = meeting.get("calendar_event_id")
    user_id = meeting.get("user_id")
    client_id = meeting.get("client_id")
    meeting_url = meeting.get("meeting_url")
    start_time = meeting.get("scheduled_start")
    
    schedule_results["meetings_processed"] += 1
    
    if not calendar_event_id:
        logger.warning(f"Meeting {meeting_id} has no calendar_event_id, skipping")
        return
    
    # Build bot configuration matching Create Bot API schema
    default_config = BotConfig()
    
    # CRITICAL: Use meeting_url as deduplication_key to prevent duplicate bots
    # If multiple users attend same meeting, only ONE bot should be scheduled
    # meeting_url is unique per meeting regardless of how many users are invited
    deduplication_key = meeting_url if meeting_url else f"{user_id}_{calendar_event_id}"
    
    # Prepare V2 API payload for scheduling bot on calendar event
    # Deduplication key ensures one bot per meeting (not per user per meeting)
    # Note: recording_mode is NOT allowed at top level for calendar events API
    bot_config_payload = {
        "deduplication_key": deduplication_key,
        "bot_config": {
            "bot_name": default_config.bot_name,
            "automatic_leave": default_config.automatic_leave,
            "recording_config": default_config.recording_config
        }
    }
    
    try:
        # Schedule bot via Recall V2 Calendar Events API
        # Uses dedup handling to gracefully handle case where another user already scheduled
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
            logger.info(f"Bot already existed for meeting {meeting_id}, linking to existing bot_id: {bot_id}")
        
        # Update meeting with bot scheduling info - CRITICAL: Set bot_id at top level for easy querying
        meeting["bot_scheduled"] = True
        meeting["bot_id"] = bot_id  # Top-level field for webhook queries
        meeting["bot_status"] = "scheduled"
        meeting["status"] = "scheduled"
        meeting["recall_bots"] = [  # Array for additional metadata
            {
                "bot_id": bot_id,
                "start_time": bot_start_time,
                "deduplication_key": bot_config_payload["deduplication_key"],
                "meeting_url": meeting_url
            }
        ]
        meeting["updated_at"] = datetime.utcnow().isoformat()
        
        meetings_container.upsert_item(meeting)
        
        schedule_results["bots_scheduled"] += 1
        
        logger.info(f"Bot scheduled for meeting {meeting_id}, bot_id: {bot_id}")
        
        log_structured(
            correlation_id=meeting_id,
            event_type="bot_scheduled" if not was_existing else "bot_linked_existing",
            data={
                "meeting_id": meeting_id,
                "calendar_event_id": calendar_event_id,
                "bot_id": bot_id,
                "user_id": user_id,
                "start_time": start_time,
                "was_existing": was_existing
            }
        )
        
    except Exception as e:
        logger.error(f"Failed to schedule bot for meeting {meeting_id}: {e}")
        
        # Mark meeting as failed
        meeting["bot_scheduled"] = False
        meeting["bot_status"] = "failed"
        meeting["status"] = "failed"
        meeting["error_message"] = str(e)
        meeting["updated_at"] = datetime.utcnow().isoformat()
        
        meetings_container.upsert_item(meeting)
        raise
