"""
Timer Trigger: Sync Calendar Events to Cosmos DB

Runs every 30 minutes to sync calendar events from Recall.ai to Cosmos DB recall-meetings.
This enables our bot scheduling timer to work with local data instead of 
constantly polling Recall's API.

For each user with calendar_connected = true:
1. Fetch events using V2 API (same as list_calendar_events endpoint)
2. Store complete event structure in recall-meetings container
3. Fetch meeting title from meeting_metadata API
4. Handle deleted events - mark as cancelled and remove bots
5. Mark events with bot_scheduled: false for the scheduler to pick up

CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting. Each user gets their own meeting record with the same calendar_event_id
but different meeting_id. The calendar_event_id field stores Recall's event ID for API calls.
"""

import azure.functions as func
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
from shared.utils import (
    recall_api_request,
    get_cosmos_container,
    log_structured
)

logger = logging.getLogger(__name__)


async def main(mytimer: func.TimerRequest) -> None:
    logger.info('recall_sync_calendar_events timer trigger started')
    
    if mytimer.past_due:
        logger.warning('Timer is running late')
    
    try:
        users_container = get_cosmos_container("recall-users")
        
        # Query all calendar records with calendar_connected = true
        # These have IDs like "google_paul@example.com" or "microsoft_paul@example.com"
        query = """
        SELECT * FROM c 
        WHERE c.calendar_connected = true 
        AND c.calendar_id != null
        """
        
        calendar_records = list(users_container.query_items(
            query,
            enable_cross_partition_query=True
        ))
        
        logger.info(f"Found {len(calendar_records)} connected calendars")
        
        sync_results = {
            "calendars_processed": 0,
            "events_synced": 0,
            "events_with_urls": 0,
            "events_deleted": 0,
            "errors": 0,
            "full_syncs": 0,
            "incremental_syncs": 0
        }
        
        for calendar_record in calendar_records:
            try:
                # Determine sync type: full (initial) or incremental (ongoing)
                last_full_sync = calendar_record.get("last_full_sync_at")
                
                if not last_full_sync:
                    # First sync - do full sync
                    logger.info(f"Initial full sync for calendar {calendar_record.get('calendar_id')}")
                    await sync_calendar(calendar_record, sync_results, updated_since=None)
                    
                    # Mark as fully synced
                    calendar_record["last_full_sync_at"] = datetime.utcnow().isoformat()
                    users_container.upsert_item(calendar_record)
                    
                    sync_results["full_syncs"] += 1
                else:
                    # Incremental sync - last 45 minutes
                    forty_five_min_ago = (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat()
                    logger.info(f"Incremental sync for calendar {calendar_record.get('calendar_id')} - last 45 minutes")
                    await sync_calendar(calendar_record, sync_results, updated_since=forty_five_min_ago)
                    
                    sync_results["incremental_syncs"] += 1
                    
            except Exception as e:
                logger.error(f"Failed to sync calendar {calendar_record.get('calendar_id')}: {e}")
                sync_results["errors"] += 1
                continue
        
        logger.info(f"Calendar sync completed: {sync_results}")
        
        # Log to Cosmos
        log_structured(
            correlation_id=f"calendar_sync_{datetime.utcnow().isoformat()}",
            event_type="calendar_sync_completed",
            data=sync_results
        )
        
    except Exception as e:
        logger.error(f"Calendar sync timer failed: {e}", exc_info=True)


async def fetch_meeting_title(bot_id: str) -> Optional[str]:
    """
    Fetch meeting title from Recall.ai meeting metadata API
    
    Args:
        bot_id: Bot ID from Recall.ai
    
    Returns:
        Meeting title string or None if not available
    """
    try:
        # First get bot details to find meeting_metadata ID
        bot_details = await recall_api_request("GET", f"/api/v1/bot/{bot_id}")
        
        # Look for meeting_metadata in recordings
        recordings = bot_details.get("recordings", [])
        if not recordings:
            return None
        
        # Check for meeting_metadata in first recording
        recording = recordings[0]
        meeting_metadata_shortcut = recording.get("media_shortcuts", {}).get("meeting_metadata")
        
        if not meeting_metadata_shortcut:
            return None
        
        # Get the meeting_metadata ID
        meeting_metadata_id = meeting_metadata_shortcut.get("id")
        if not meeting_metadata_id:
            return None
        
        # Fetch the actual metadata
        metadata_response = await recall_api_request("GET", f"/api/v1/meeting_metadata/{meeting_metadata_id}/")
        
        # Extract title from the data
        metadata_data = metadata_response.get("data", {})
        title = metadata_data.get("title")
        
        return title
        
    except Exception as e:
        logger.warning(f"Failed to fetch meeting title for bot {bot_id}: {e}")
        return None


async def sync_calendar(
    calendar_record: Dict[str, Any], 
    sync_results: Dict[str, int],
    updated_since: Optional[str] = None
) -> None:
    """
    Sync calendar events for a single calendar to recall-meetings container
    
    Args:
        calendar_record: Calendar document from recall-users
        sync_results: Stats dict to update
        updated_since: Optional ISO timestamp for incremental sync (only fetch events updated since this time)
    """
    user_id = calendar_record.get("user_id")
    client_id = calendar_record.get("client_id")
    calendar_id = calendar_record.get("calendar_id")
    calendar_provider = calendar_record.get("calendar_provider")
    
    if not calendar_id:
        logger.warning(f"Calendar record missing calendar_id: {calendar_record.get('id')}")
        return
    
    # Fetch events from Recall.ai V2 API
    try:
        params = {"calendar_id": calendar_id}
        
        # Add incremental sync filter if provided
        if updated_since:
            params["updated_at__gte"] = updated_since
            logger.info(f"Incremental sync for calendar {calendar_id} - fetching events updated since {updated_since}")
        else:
            logger.info(f"Full sync for calendar {calendar_id}")
        
        events_response = await recall_api_request(
            method="GET",
            endpoint="/api/v2/calendar-events/",
            params=params
        )
    except Exception as e:
        logger.error(f"Failed to fetch events for calendar {calendar_id}: {e}")
        raise
    
    events = events_response.get("results", [])
    
    # Store events in recall-meetings container
    meetings_container = get_cosmos_container("recall-meetings")
    
    for event in events:
        event_id = event.get("id")
        meeting_url = event.get("meeting_url")
        
        # Only process events with meeting URLs
        if not meeting_url:
            continue
        
        sync_results["events_with_urls"] += 1
        
        # CRITICAL: Use user_id + event_id as meeting_id to support multiple users in same meeting
        # Each user gets their own meeting record, preventing overwrites when 2 users share a meeting
        # Format: "{user_id}_{calendar_event_id}"
        meeting_id = f"{user_id}_{event_id}"
        
        # Check if event already exists
        try:
            existing_meeting = meetings_container.read_item(
                item=meeting_id,
                partition_key=meeting_id
            )
        except:
            existing_meeting = None
        
        # Preserve bot scheduling info if exists
        bot_scheduled = existing_meeting.get("bot_scheduled", False) if existing_meeting else False
        bot_id = existing_meeting.get("bot_id") if existing_meeting else None
        bot_status = existing_meeting.get("bot_status") if existing_meeting else None
        
        # Check if event is deleted
        is_deleted = event.get("is_deleted", False)
        
        # Get recall_bots from new event data (Recall's source of truth)
        recall_bots = event.get("bots", [])
        
        # If event is deleted, remove bot and update status
        if is_deleted:
            logger.info(f"Event {meeting_id} marked as deleted - removing bot if scheduled")
            
            # If bot is scheduled, cancel it via Recall API
            if bot_id and bot_status not in ["done", "fatal", "recording_denied", "cancelled"]:
                try:
                    # Remove bot from calendar event
                    await recall_api_request(
                        method="DELETE",
                        endpoint=f"/api/v2/calendar-events/{event_id}/bot/"
                    )
                    logger.info(f"Bot {bot_id} removed from deleted event {meeting_id}")
                except Exception as e:
                    logger.error(f"Failed to remove bot from deleted event {meeting_id}: {e}")
            
            # Update meeting document to reflect deletion
            meeting_doc = {
                "id": meeting_id,
                "meeting_id": meeting_id,  # Format: {user_id}_{calendar_event_id}
                "user_id": user_id,
                "client_id": client_id,
                "calendar_event_id": event_id,  # Recall's event ID for API calls
                "calendar_id": event.get("calendar_id"),
                "meeting_url": meeting_url,
                "meeting_title": existing_meeting.get("meeting_title") if existing_meeting else None,
                "meeting_platform": event.get("meeting_platform"),
                "scheduled_start": event.get("start_time"),
                "scheduled_end": event.get("end_time"),
                "platform": event.get("platform"),
                "platform_id": event.get("platform_id"),
                "ical_uid": event.get("ical_uid"),
                "is_deleted": True,
                "status": "cancelled",
                "bot_scheduled": False,
                "bot_id": None,
                "bot_status": "cancelled",
                "recall_bots": [],
                "created_at": existing_meeting.get("created_at") if existing_meeting else event.get("created_at"),
                "updated_at": event.get("updated_at"),
                "synced_at": datetime.utcnow().isoformat()
            }
            
            meetings_container.upsert_item(meeting_doc)
            sync_results["events_deleted"] += 1
            continue
        
        # If Recall has bots scheduled, extract bot_id to top level
        if recall_bots:
            # Extract bot_id from first bot in array to top-level field
            if recall_bots[0].get("bot_id"):
                bot_id = recall_bots[0].get("bot_id")  # ALWAYS update from Recall's data
                bot_scheduled = True
                # Only update bot_status if not already in a terminal state
                if bot_status not in ["done", "fatal", "recording_denied"]:
                    bot_status = "scheduled"
        
        # Determine status
        if bot_scheduled:
            status = existing_meeting.get("status", "scheduled") if existing_meeting else "scheduled"
        else:
            status = "pending"
        
        # Fetch meeting title from Recall.ai meeting metadata API
        meeting_title = None
        if bot_id:
            try:
                meeting_title = await fetch_meeting_title(bot_id)
                if meeting_title:
                    logger.info(f"Fetched meeting title for {meeting_id}: {meeting_title}")
            except Exception as e:
                logger.warning(f"Failed to fetch meeting title for {meeting_id}: {e}")
        
        # Create complete meeting document with calendar event data
        meeting_doc = {
            "id": meeting_id,
            "meeting_id": meeting_id,  # Format: {user_id}_{calendar_event_id}
            "user_id": user_id,
            "client_id": client_id,
            "calendar_event_id": event_id,  # Recall's event ID for API calls
            "calendar_id": event.get("calendar_id"),
            "meeting_url": meeting_url,
            "meeting_title": meeting_title,
            "meeting_platform": event.get("meeting_platform"),
            "scheduled_start": event.get("start_time"),
            "scheduled_end": event.get("end_time"),
            "platform": event.get("platform"),
            "platform_id": event.get("platform_id"),
            "ical_uid": event.get("ical_uid"),
            "is_deleted": False,
            "status": status,
            "bot_scheduled": bot_scheduled,
            "bot_id": bot_id,
            "bot_status": bot_status,
            "recall_bots": recall_bots,
            "created_at": existing_meeting.get("created_at") if existing_meeting else event.get("created_at"),
            "updated_at": event.get("updated_at"),
            "synced_at": datetime.utcnow().isoformat()
        }
        
        meetings_container.upsert_item(meeting_doc)
        sync_results["events_synced"] += 1
    
    sync_results["calendars_processed"] += 1
    logger.info(f"Synced {sync_results['events_synced']} events for calendar {calendar_id} (user: {user_id})")
