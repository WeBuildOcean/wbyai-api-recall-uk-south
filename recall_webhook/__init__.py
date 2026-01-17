"""
HTTP Trigger: Recall.ai Webhook Handler with Svix Signature Verification

Handles webhooks from Recall.ai (via Svix):
- Verifies webhook signatures using Svix
- bot.done: Fetch transcript and apply AI extraction
- bot.in_call_recording: Fetch meeting title from metadata
- bot.fatal: Handle bot failures
- bot.recording_permission_denied: Alert user
- calendar.sync_events: Trigger incremental calendar sync
- calendar.update: Update calendar connection status
- transcript.done: Process completed transcripts
- slack_team.*: Manage Slack workspace integrations

CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting. When a bot completes, we find ALL meeting records by bot_id and update
each one. Transcripts are stored with shared_transcript_id (transcript_{bot_id}) so all users
can access the same transcript data.
"""

import azure.functions as func
import json
import logging
from datetime import datetime, timezone
from svix.webhooks import Webhook, WebhookVerificationError
from shared.utils import (
    recall_api_request,
    get_cosmos_container,
    get_cosmos_client,
    log_structured,
    store_log_entry,
    get_secret,
    fetch_meeting_metadata,
    schedule_bot_with_dedup_handling
)
from shared.ai_extraction import AIExtractionService
from shared.models import TranscriptRecord
from shared.application_logging_sync import log_info_sync, log_warning_sync, log_error_sync

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_webhook function triggered')
    
    # Get raw body for signature verification (CRITICAL - must be raw bytes)
    try:
        raw_body = req.get_body()
        body_str = raw_body.decode('utf-8')
    except Exception as e:
        logger.error(f"Failed to get request body: {e}")
        return func.HttpResponse("Invalid request body", status_code=400)
    
    # Extract Svix headers
    svix_id = req.headers.get('svix-id')
    svix_timestamp = req.headers.get('svix-timestamp')
    svix_signature = req.headers.get('svix-signature')
    
    # Check for local testing bypass header
    bypass_verification = req.headers.get('X-Local-Testing') == 'true'
    
    if not svix_id or not svix_timestamp or not svix_signature:
        if bypass_verification:
            logger.warning("BYPASSING signature verification for local testing (X-Local-Testing: true)")
        else:
            logger.error("Missing Svix headers for signature verification")
            return func.HttpResponse("Missing signature headers", status_code=401)
    
    # Verify webhook signature (skip if local testing bypass enabled)
    if not bypass_verification:
        try:
            webhook_secret = get_secret("RECALL-WEBHOOK-SECRET")
            wh = Webhook(webhook_secret)
            
            # Verify signature - throws WebhookVerificationError if invalid
            headers_dict = {
                "svix-id": svix_id,
                "svix-timestamp": svix_timestamp,
                "svix-signature": svix_signature
            }
            
            # This will raise an exception if verification fails
            verified_payload = wh.verify(body_str, headers_dict)
            
            logger.info(f"Webhook signature verified successfully, svix-id: {svix_id}")
            
        except WebhookVerificationError as e:
            logger.error(f"Webhook signature verification failed: {e}")
            return func.HttpResponse("Invalid webhook signature", status_code=401)
        except Exception as e:
            logger.error(f"Webhook verification error: {e}")
            return func.HttpResponse("Webhook verification failed", status_code=500)
    else:
        logger.warning("⚠️  SIGNATURE VERIFICATION BYPASSED FOR LOCAL TESTING ⚠️")
    
    # Parse verified payload
    try:
        req_body = json.loads(body_str)
    except ValueError as e:
        logger.error(f"Invalid JSON in webhook body: {e}")
        return func.HttpResponse("Invalid JSON", status_code=400)
    
    # Correct payload structure: {"event": "bot.done", "data": {...}}
    event_type = req_body.get("event")
    event_data = req_body.get("data", {})
    
    if not event_type:
        logger.error("No event type in webhook payload")
        return func.HttpResponse("Missing event type", status_code=400)
    
    logger.info(f"Processing verified webhook event: {event_type}")
    
    try:
        # Bot lifecycle events
        if event_type == "bot.done":
            await handle_bot_done(event_data)
        elif event_type == "bot.fatal":
            await handle_bot_fatal(event_data)
        elif event_type == "bot.recording_permission_denied":
            await handle_recording_permission_denied(event_data)
        elif event_type == "bot.in_call_recording":
            await handle_bot_in_call_recording(event_data)
        elif event_type == "bot.in_waiting_room":
            await handle_bot_in_waiting_room(event_data)
        
        # Transcript events
        elif event_type == "transcript.done":
            await handle_transcript_done(event_data)
        elif event_type == "transcript.failed":
            await handle_transcript_failed(event_data)
        
        # Calendar events
        elif event_type == "calendar.sync_events":
            await handle_calendar_sync_events(event_data)
        elif event_type == "calendar.update":
            await handle_calendar_update(event_data)
        
        # Slack events
        elif event_type == "slack_team.invited":
            await handle_slack_team_invited(event_data)
        elif event_type == "slack_team.access_revoked":
            await handle_slack_team_revoked(event_data)
        
        else:
            logger.warning(f"Unhandled webhook event type: {event_type}")
        
        return func.HttpResponse("OK", status_code=200)
        
    except Exception as e:
        logger.error(f"Webhook processing failed: {e}", exc_info=True)
        return func.HttpResponse(f"Error: {str(e)}", status_code=500)


async def handle_bot_done(event_data: dict):
    """
    Handle bot.done event - bot finished, recording ready
    
    Payload structure:
    {
      "bot": {"id": "uuid", "metadata": {}},
      "transcript": {"id": "uuid", "metadata": {}},  // May not be present in bot.done
      "data": {"code": "done", "sub_code": null, "updated_at": "..."}
    }
    """
    bot_id = event_data.get("bot", {}).get("id")
    transcript_id = event_data.get("transcript", {}).get("id")  # Try to get from payload first
    started_at = None
    completed_at = None
    
    if not bot_id:
        logger.error("No bot.id in bot.done event")
        return
    
    logger.info(f"Processing bot.done for bot_id: {bot_id}, transcript_id: {transcript_id}")
    
    # Find ALL associated meeting records (may be multiple users in same meeting)
    meetings_container = get_cosmos_container("recall-meetings")
    query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
    meetings = list(meetings_container.query_items(query, enable_cross_partition_query=True))
    
    if not meetings:
        logger.warning(f"No meeting record found for bot_id: {bot_id}")
        return
    
    logger.info(f"Found {len(meetings)} meeting record(s) for bot_id: {bot_id}")
    
    # Use FIRST meeting's details for transcript storage (primary record)
    primary_meeting = meetings[0]
    meeting_id = primary_meeting["meeting_id"]
    user_id = primary_meeting.get("user_id")
    client_id = primary_meeting.get("client_id", "default")
    
    # Retrieve bot details to get transcript_id from media_shortcuts
    if not transcript_id:
        try:
            bot_details = await recall_api_request("GET", f"/api/v1/bot/{bot_id}")
            logger.info(f"Bot details retrieved for {bot_id}")
            
            # Extract transcript_id from recordings -> media_shortcuts -> transcript
            recordings = bot_details.get("recordings", [])
            if recordings and len(recordings) > 0:
                media_shortcuts = recordings[0].get("media_shortcuts", {})
                transcript_shortcut = media_shortcuts.get("transcript", {})
                transcript_id = transcript_shortcut.get("id")
                
                # Also extract recording timestamps for analytics
                started_at = recordings[0].get("started_at")
                completed_at = recordings[0].get("completed_at")
            else:
                logger.warning(f"No recordings found for bot {bot_id}")
                
        except Exception as e:
            logger.error(f"Failed to retrieve bot details: {e}")
    
    # Check if we have transcript_id
    if not transcript_id:
        logger.error(f"No transcript_id found for bot {bot_id}")
        # Update ALL meetings for this bot
        for meeting in meetings:
            meeting["status"] = "completed_no_transcript"
            meeting["error_message"] = "No transcript_id available"
            meeting["updated_at"] = datetime.utcnow().isoformat()
            meetings_container.upsert_item(meeting)
        return
    
    # Fetch transcript metadata using new V1 endpoint
    try:
        transcript_response = await recall_api_request("GET", f"/api/v1/transcript/{transcript_id}/")
        logger.info(f"Transcript metadata fetched for transcript_id: {transcript_id}")
        
        # Extract download URL from response
        download_url = transcript_response.get("data", {}).get("download_url")
        
        if not download_url:
            logger.error(f"No download_url in transcript response for {transcript_id}")
            # Update ALL meetings for this bot
            for meeting in meetings:
                meeting["status"] = "completed_no_transcript"
                meeting["error_message"] = "No download_url in transcript response"
                meeting["updated_at"] = datetime.utcnow().isoformat()
                meetings_container.upsert_item(meeting)
            return
        
        # Download actual transcript data from S3 URL
        import httpx
        async with httpx.AsyncClient() as client:
            transcript_download_response = await client.get(download_url)
            transcript_download_response.raise_for_status()
            transcript_data = transcript_download_response.json()
        
        logger.info(f"Transcript data downloaded for transcript_id: {transcript_id}")
        
    except Exception as e:
        logger.error(f"Failed to fetch transcript for {transcript_id}: {e}")
        # Mark ALL meetings as completed but with error
        for meeting in meetings:
            meeting["status"] = "completed_no_transcript"
            meeting["error_message"] = str(e)
            meeting["updated_at"] = datetime.utcnow().isoformat()
            meetings_container.upsert_item(meeting)
            
            # Log error to Cosmos
            log_error_sync(
                user_id=meeting.get("user_id", "unknown"),
                client_id=meeting.get("client_id", "default"),
                message=f"[RECALL] Failed to fetch transcript for bot {bot_id}",
                correlation_id=bot_id,
                error=e,
                meeting_id=meeting["meeting_id"],
                transcript_id=transcript_id
            )
        return
    
    # Check user settings for anonymization
    settings_container = get_cosmos_container("recall-settings")
    user_settings = None
    anonymization_enabled = False
    
    try:
        user_settings = settings_container.read_item(item=user_id, partition_key=user_id)
        anonymization_enabled = user_settings.get("settings", {}).get("anonymisation", False)
        logger.info(f"User {user_id} anonymization setting: {anonymization_enabled}")
    except Exception as e:
        logger.warning(f"Could not retrieve settings for user {user_id}: {e}. Defaulting to no anonymization.")
    
    # Apply PII anonymization if enabled
    if anonymization_enabled:
        logger.info(f"Applying PII anonymization for meeting {meeting_id}")
        transcript_data = anonymize_transcript(transcript_data)
    
    # Store transcript record (with or without anonymization)
    # Use bot_id as the shared transcript identifier so all users reference same transcript
    shared_transcript_id = f"transcript_{bot_id}"
    
    transcript_record = TranscriptRecord(
        id=shared_transcript_id,
        meeting_id=meeting_id,  # Primary meeting_id for legacy compatibility
        bot_id=bot_id,
        user_id=user_id,
        client_id=client_id,
        user_email=user_id,  # Compatibility
        transcript_data=transcript_data,
        participants=extract_participants(transcript_data),
        word_count=count_words(transcript_data)
    )
    
    transcripts_container = get_cosmos_container("recall-transcripts")
    # Convert to dict and serialize datetimes to ISO strings
    transcript_doc = transcript_record.dict(by_alias=True)
    transcript_doc["created_at"] = transcript_record.created_at.isoformat()
    transcripts_container.upsert_item(transcript_doc)
    
    logger.info(f"Shared transcript stored with ID: {shared_transcript_id}")
    
    # Log transcript storage to Cosmos
    log_info_sync(
        user_id=user_id,
        client_id=client_id,
        message=f"[RECALL] Transcript stored successfully for bot {bot_id}",
        correlation_id=bot_id,
        meeting_id=meeting_id,
        shared_transcript_id=shared_transcript_id,
        word_count=transcript_record.word_count,
        participant_count=len(meetings)
    )
    
    # Write analytics to recall-agent-actions container (ONCE per bot)
    try:
        from datetime import datetime as dt
        
        # Get analytics container from different database
        cosmos_client = get_cosmos_client()
        analytics_database = cosmos_client.get_database_client("analytics")
        analytics_container = analytics_database.get_container_client("recall-agent-actions")
        
        # Calculate recording duration in seconds
        duration_seconds = None
        if started_at and completed_at:
            start_time = dt.fromisoformat(started_at.replace('Z', '+00:00'))
            end_time = dt.fromisoformat(completed_at.replace('Z', '+00:00'))
            duration_seconds = int((end_time - start_time).total_seconds())
        
        # Create analytics record using bot_id (not meeting_id) for uniqueness
        analytics_doc = {
            "id": f"action_{bot_id}",
            "meeting_id": meeting_id,  # Primary meeting for reference
            "bot_id": bot_id,
            "user_id": user_id,
            "client_id": client_id,
            "action_type": "meeting_recorded",
            "recording_duration_seconds": duration_seconds,
            "started_at": started_at,
            "completed_at": completed_at,
            "word_count": transcript_record.word_count,
            "participant_count": len(meetings),  # Number of users in meeting
            "created_at": datetime.utcnow().isoformat()
        }
        
        analytics_container.upsert_item(analytics_doc)
        logger.info(f"Analytics recorded for bot {bot_id}: {duration_seconds}s, {len(meetings)} users, {len(transcript_record.participants)} participants")
        
    except Exception as e:
        logger.error(f"Failed to write analytics: {e}")
        # Don't fail webhook if analytics write fails
    
    # Queue preprocessing ONCE (async, non-blocking)
    try:
        from azure.servicebus.aio import ServiceBusClient
        from azure.servicebus import ServiceBusMessage
        
        service_bus_conn = get_secret("SERVICE-BUS-CONN")  # Hyphen in Key Vault
        queue_name = "recall-preprocessing"
        
        # Create message for preprocessing using shared transcript ID
        message_body = {
            "meeting_id": meeting_id,  # Primary meeting for reference
            "bot_id": bot_id,
            "user_id": user_id,
            "client_id": client_id,
            "transcript_id": shared_transcript_id,  # Shared transcript ID
            "all_meeting_ids": [m["meeting_id"] for m in meetings]  # All meetings to update
        }
        
        async with ServiceBusClient.from_connection_string(service_bus_conn) as client:
            sender = client.get_queue_sender(queue_name=queue_name)
            async with sender:
                message = ServiceBusMessage(json.dumps(message_body))
                await sender.send_messages(message)
                logger.info(f"Preprocessing queued for bot {bot_id} with {len(meetings)} meeting(s)")
                
                # Log preprocessing queue to Cosmos
                log_info_sync(
                    user_id=user_id,
                    client_id=client_id,
                    message=f"[RECALL] Preprocessing queued for bot {bot_id}",
                    correlation_id=bot_id,
                    meeting_id=meeting_id,
                    meeting_count=len(meetings)
                )
        
    except Exception as e:
        logger.error(f"Failed to queue preprocessing: {e}")
        # Don't fail the webhook - transcript is already stored
        # Preprocessing can be triggered manually later
        
        # Log error to Cosmos
        log_error_sync(
            user_id=user_id,
            client_id=client_id,
            message=f"[RECALL] Failed to queue preprocessing for bot {bot_id}",
            correlation_id=bot_id,
            error=e,
            meeting_id=meeting_id
        )
    
    # Update ALL meeting records with completion status
    actual_end = datetime.utcnow().isoformat()
    for meeting in meetings:
        meeting["status"] = "completed"
        meeting["bot_status"] = "done"
        meeting["actual_end"] = actual_end
        meeting["updated_at"] = actual_end
        meeting["shared_transcript_id"] = shared_transcript_id  # Reference to shared transcript
        meetings_container.upsert_item(meeting)
        logger.info(f"Updated meeting {meeting['meeting_id']} for user {meeting['user_id']}")
    
    log_structured(
        correlation_id=bot_id,
        event_type="transcript_processed",
        data={
            "bot_id": bot_id,
            "meeting_count": len(meetings),
            "word_count": transcript_record.word_count,
            "shared_transcript_id": shared_transcript_id
        }
    )
    
    logger.info(f"Transcript processed successfully for bot {bot_id}: {len(meetings)} meeting(s) updated")


async def handle_bot_fatal(event_data: dict):
    """
    Handle bot.fatal event - bot failed to join meeting
    
    Payload structure:
    {
      "bot": {"id": "uuid", "metadata": {}},
      "data": {"code": "fatal", "sub_code": "invalid_meeting_url", "updated_at": "..."}
    }
    """
    bot_id = event_data.get("bot", {}).get("id")
    sub_code = event_data.get("data", {}).get("sub_code")
    
    if not bot_id:
        logger.error("No bot.id in bot.fatal event")
        return
    
    logger.error(f"Bot fatal error: bot_id={bot_id}, sub_code={sub_code}")
    
    # Find and update ALL meeting records
    meetings_container = get_cosmos_container("recall-meetings")
    query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
    meetings = list(meetings_container.query_items(query, enable_cross_partition_query=True))
    
    if meetings:
        for meeting in meetings:
            meeting["status"] = "failed"
            meeting["bot_status"] = "fatal"
            meeting["error_message"] = f"Bot fatal error: {sub_code}"
            meeting["error_code"] = sub_code
            meeting["updated_at"] = datetime.utcnow().isoformat()
            meetings_container.upsert_item(meeting)
            logger.info(f"Meeting {meeting['meeting_id']} marked as failed due to bot fatal error")
            
            # Log error to Cosmos
            log_error_sync(
                user_id=meeting.get("user_id", "unknown"),
                client_id=meeting.get("client_id", "default"),
                message=f"[RECALL] Bot fatal error: {sub_code}",
                correlation_id=bot_id,
                meeting_id=meeting["meeting_id"],
                sub_code=sub_code
            )
        
        log_structured(
            correlation_id=bot_id,
            event_type="bot_fatal",
            data={
                "bot_id": bot_id,
                "sub_code": sub_code,
                "meeting_count": len(meetings)
            }
        )


async def handle_recording_permission_denied(event_data: dict):
    """
    Handle bot.recording_permission_denied - host denied recording
    
    Payload structure:
    {
      "bot": {"id": "uuid", "metadata": {}},
      "data": {"code": "recording_permission_denied", "sub_code": "permission_denied_by_host", ...}
    }
    """
    bot_id = event_data.get("bot", {}).get("id")
    sub_code = event_data.get("data", {}).get("sub_code")
    
    if not bot_id:
        logger.error("No bot.id in recording_permission_denied event")
        return
    
    logger.warning(f"Recording permission denied: bot_id={bot_id}, sub_code={sub_code}")
    
    # Update ALL meeting records
    meetings_container = get_cosmos_container("recall-meetings")
    query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
    meetings = list(meetings_container.query_items(query, enable_cross_partition_query=True))
    
    if meetings:
        for meeting in meetings:
            meeting["status"] = "failed"
            meeting["bot_status"] = "recording_denied"
            meeting["error_message"] = f"Recording permission denied: {sub_code}"
            meeting["error_code"] = sub_code
            meeting["updated_at"] = datetime.utcnow().isoformat()
            meetings_container.upsert_item(meeting)
            
            # Log warning to Cosmos
            log_warning_sync(
                user_id=meeting.get("user_id", "unknown"),
                client_id=meeting.get("client_id", "default"),
                message=f"[RECALL] Recording permission denied: {sub_code}",
                correlation_id=bot_id,
                meeting_id=meeting["meeting_id"],
                sub_code=sub_code
            )
        
        log_structured(
            correlation_id=bot_id,
            event_type="recording_permission_denied",
            data={
                "bot_id": bot_id,
                "sub_code": sub_code,
                "meeting_count": len(meetings)
            }
        )


async def handle_bot_in_call_recording(event_data: dict):
    """
    Handle bot.in_call_recording - bot is actively recording
    Fetch meeting title from metadata
    """
    bot_id = event_data.get("bot", {}).get("id")
    
    if not bot_id:
        return
    
    logger.info(f"Bot in call recording: {bot_id}")
    
    # Update ALL meeting records to in_progress
    meetings_container = get_cosmos_container("recall-meetings")
    query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
    meetings = list(meetings_container.query_items(query, enable_cross_partition_query=True))
    
    if meetings:
        # Fetch meeting title from metadata ONCE
        meeting_title = await fetch_meeting_metadata(bot_id)
        if meeting_title:
            logger.info(f"Meeting title fetched for {bot_id}: {meeting_title}")
        
        actual_start = datetime.utcnow().isoformat()
        for meeting in meetings:
            meeting["status"] = "in_progress"
            meeting["bot_status"] = "recording"
            meeting["actual_start"] = actual_start
            meeting["updated_at"] = actual_start
            
            if meeting_title:
                meeting["meeting_title"] = meeting_title
            
            meetings_container.upsert_item(meeting)
            
            # Log recording start to Cosmos
            log_info_sync(
                user_id=meeting.get("user_id", "unknown"),
                client_id=meeting.get("client_id", "default"),
                message=f"[RECALL] Bot recording started for meeting",
                correlation_id=bot_id,
                meeting_id=meeting["meeting_id"],
                meeting_title=meeting_title if meeting_title else "Unknown"
            )


async def handle_bot_in_waiting_room(event_data: dict):
    """Handle bot.in_waiting_room - bot waiting for host to admit"""
    bot_id = event_data.get("bot", {}).get("id")
    
    if not bot_id:
        return
    
    logger.info(f"Bot in waiting room: {bot_id}")
    
    meetings_container = get_cosmos_container("recall-meetings")
    query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
    meetings = list(meetings_container.query_items(query, enable_cross_partition_query=True))
    
    if meetings:
        updated_at = datetime.utcnow().isoformat()
        for meeting in meetings:
            meeting["bot_status"] = "waiting_room"
            meeting["updated_at"] = updated_at
            meetings_container.upsert_item(meeting)


async def handle_transcript_done(event_data: dict):
    """
    Handle transcript.done - transcript generation completed
    
    Payload structure:
    {
      "bot": {"id": "uuid", "metadata": {}},
      "transcript": {"id": "uuid", "metadata": {}},
      "recording": {"id": "uuid", "metadata": {}},
      "data": {"code": "done", ...}
    }
    """
    bot_id = event_data.get("bot", {}).get("id")
    transcript_id = event_data.get("transcript", {}).get("id")
    
    logger.info(f"Transcript done: bot_id={bot_id}, transcript_id={transcript_id}")
    
    # This is similar to bot.done but specifically for transcript
    # We can use this as a fallback or confirmation
    await handle_bot_done(event_data)


async def handle_transcript_failed(event_data: dict):
    """Handle transcript.failed - transcript generation failed"""
    bot_id = event_data.get("bot", {}).get("id")
    transcript_id = event_data.get("transcript", {}).get("id")
    
    logger.error(f"Transcript failed: bot_id={bot_id}, transcript_id={transcript_id}")
    
    # Mark ALL meetings as completed but with transcript error
    meetings_container = get_cosmos_container("recall-meetings")
    query = f"SELECT * FROM c WHERE c.bot_id = '{bot_id}'"
    meetings = list(meetings_container.query_items(query, enable_cross_partition_query=True))
    
    if meetings:
        updated_at = datetime.utcnow().isoformat()
        for meeting in meetings:
            meeting["status"] = "completed_no_transcript"
            meeting["error_message"] = "Transcript generation failed"
            meeting["updated_at"] = updated_at
            meetings_container.upsert_item(meeting)
            
            # Log error to Cosmos
            log_error_sync(
                user_id=meeting.get("user_id", "unknown"),
                client_id=meeting.get("client_id", "default"),
                message=f"[RECALL] Transcript generation failed",
                correlation_id=bot_id,
                meeting_id=meeting["meeting_id"],
                transcript_id=transcript_id
            )


async def handle_calendar_sync_events(event_data: dict):
    """
    Handle calendar.sync_events - calendar events updated
    
    Payload structure:
    {
      "calendar_id": "cal_abc123",
      "last_updated_ts": "2025-01-29T23:49:58.570998+00:00"
    }
    
    Trigger INCREMENTAL sync for this calendar using last_updated_ts,
    then immediately schedule bots for any urgent meetings (starting soon or already in progress)
    """
    calendar_id = event_data.get("calendar_id")
    last_updated_ts = event_data.get("last_updated_ts")
    
    if not calendar_id:
        logger.error("No calendar_id in calendar.sync_events")
        return
    
    logger.info(f"Calendar sync events webhook: calendar_id={calendar_id}, last_updated={last_updated_ts}")
    
    # Find user by calendar_id
    users_container = get_cosmos_container("recall-users")
    query = f"SELECT * FROM c WHERE c.calendar_id = '{calendar_id}'"
    users = list(users_container.query_items(query, enable_cross_partition_query=True))
    
    if not users:
        logger.warning(f"No user found for calendar_id: {calendar_id}")
        return
    
    calendar_record = users[0]
    user_id = calendar_record.get("user_id")
    
    # Trigger INCREMENTAL sync using last_updated_ts from webhook
    try:
        # Import the sync function from the timer module
        from recall_sync_calendar_events import sync_calendar
        
        sync_results = {"calendars_processed": 0, "events_synced": 0, "events_with_urls": 0, "errors": 0}
        
        # Pass last_updated_ts for incremental sync (only fetch events updated since this timestamp)
        await sync_calendar(calendar_record, sync_results, updated_since=last_updated_ts)
        
        logger.info(f"Incremental sync completed for calendar {calendar_id}: {sync_results}")
        
        log_structured(
            correlation_id=calendar_id,
            event_type="calendar_sync_webhook",
            data={
                "calendar_id": calendar_id,
                "user_id": user_id,
                "last_updated_ts": last_updated_ts,
                "sync_results": sync_results,
                "sync_type": "incremental"
            }
        )
        
        # IMMEDIATELY schedule bots for urgent meetings (starting soon or already in progress)
        await schedule_urgent_meetings(user_id, calendar_id)
        
    except Exception as e:
        logger.error(f"Failed to sync calendar {calendar_id}: {e}")


async def handle_calendar_update(event_data: dict):
    """
    Handle calendar.update - calendar status changed
    
    Payload structure:
    {
      "calendar_id": "cal_abc123"
    }
    
    Re-fetch calendar to check if disconnected
    """
    calendar_id = event_data.get("calendar_id")
    
    if not calendar_id:
        logger.error("No calendar_id in calendar.update")
        return
    
    logger.info(f"Calendar update webhook: calendar_id={calendar_id}")
    
    # Retrieve calendar details from Recall
    try:
        calendar_details = await recall_api_request("GET", f"/api/v1/calendar/{calendar_id}")
        status = calendar_details.get("status")
        
        logger.info(f"Calendar {calendar_id} status: {status}")
        
        # Update user record if calendar disconnected
        if status == "disconnected":
            users_container = get_cosmos_container("recall-users")
            query = f"SELECT * FROM c WHERE c.calendar_id = '{calendar_id}'"
            users = list(users_container.query_items(query, enable_cross_partition_query=True))
            
            if users:
                user = users[0]
                user["calendar_connected"] = False
                user["calendar_status"] = "disconnected"
                user["updated_at"] = datetime.utcnow().isoformat()
                users_container.upsert_item(user)
                
                logger.info(f"User {user['user_id']} calendar marked as disconnected")
                
                log_structured(
                    correlation_id=calendar_id,
                    event_type="calendar_disconnected",
                    data={
                        "calendar_id": calendar_id,
                        "user_id": user["user_id"]
                    }
                )
        
    except Exception as e:
        logger.error(f"Failed to retrieve calendar {calendar_id}: {e}")


async def handle_slack_team_invited(event_data: dict):
    """Handle slack_team.invited - activate bot in workspace"""
    slack_team_id = event_data.get("slack_team_id")
    
    if not slack_team_id:
        logger.error("No slack_team_id in slack_team.invited event")
        return
    
    logger.info(f"Slack team invited: {slack_team_id}")
    
    try:
        await recall_api_request(
            "PATCH",
            f"/api/v2/slack-teams/{slack_team_id}",
            json_data={"bot_name": "WebuildYourAI - AI Transcription"}
        )
        logger.info(f"Slack bot activated for team: {slack_team_id}")
    except Exception as e:
        logger.error(f"Failed to activate Slack bot: {e}")


async def handle_slack_team_revoked(event_data: dict):
    """Handle slack_team.access_revoked - cleanup integration"""
    slack_team_id = event_data.get("slack_team_id")
    
    if not slack_team_id:
        logger.error("No slack_team_id in slack_team.access_revoked event")
        return
    
    logger.info(f"Slack team access revoked: {slack_team_id}")
    
    try:
        await recall_api_request("DELETE", f"/api/v2/slack-teams/{slack_team_id}")
        logger.info(f"Slack team removed: {slack_team_id}")
    except Exception as e:
        logger.error(f"Failed to remove Slack team: {e}")


def anonymize_transcript(transcript_data: list) -> list:
    """
    Anonymize PII in transcript data by replacing participant names and emails
    with generic identifiers (Attendee 1, Attendee 2, etc.)
    
    Organizers are always labeled as "Organizer 1", "Organizer 2", etc.
    Other participants are labeled as "Attendee 1", "Attendee 2", etc.
    
    CRITICAL: Participants are matched by EMAIL ADDRESS first, then by ID.
    This handles disconnect/reconnect scenarios where same email gets different participant IDs.
    
    Args:
        transcript_data: Raw transcript data from Recall.ai
    
    Returns:
        Anonymized transcript data with PII replaced
    """
    # Build participant mapping: email/id -> anonymized
    participant_mapping = {}  # Key: email (or id if no email)
    organizer_counter = 1
    attendee_counter = 1
    
    # First pass: identify all unique participants by EMAIL (not ID) and their roles
    for turn in transcript_data:
        participant_info = turn.get("participant", {})
        participant_id = participant_info.get("id")
        participant_name = participant_info.get("name")
        participant_email = participant_info.get("email", "")
        
        # CRITICAL: Use email as primary key, fallback to ID if no email
        # This prevents duplicate participants when same person reconnects with different ID
        if participant_email:
            participant_key = participant_email
        else:
            participant_key = participant_id
        
        if participant_key and participant_key not in participant_mapping:
            # Check if this participant is an organizer
            extra_data = participant_info.get("extra_data", {})
            meeting_role = None
            
            # Check Microsoft Teams role
            if "microsoft_teams" in extra_data:
                meeting_role = extra_data["microsoft_teams"].get("meeting_role")
            
            # Assign anonymized name based on role
            if meeting_role == "organizer":
                anonymized_name = f"Organizer {organizer_counter}"
                anonymized_email = f"organizer{organizer_counter}@webuildyourai.com"
                organizer_counter += 1
            else:
                anonymized_name = f"Attendee {attendee_counter}"
                anonymized_email = f"attendee{attendee_counter}@webuildyourai.com"
                attendee_counter += 1
            
            participant_mapping[participant_key] = {
                "name": anonymized_name,
                "email": anonymized_email,
                "original_name": participant_name
            }
    
    logger.info(f"Anonymizing {len(participant_mapping)} participants in transcript: {organizer_counter - 1} organizers, {attendee_counter - 1} attendees")
    
    # Second pass: replace all PII with anonymized values
    anonymized_transcript = []
    
    for turn in transcript_data:
        anonymized_turn = turn.copy()
        participant_info = turn.get("participant", {})
        participant_id = participant_info.get("id")
        participant_email = participant_info.get("email", "")
        
        # Use same key logic as first pass
        if participant_email:
            participant_key = participant_email
        else:
            participant_key = participant_id
        
        if participant_key and participant_key in participant_mapping:
            mapping = participant_mapping[participant_key]
            
            # Replace participant data
            anonymized_participant = participant_info.copy()
            anonymized_participant["name"] = mapping["name"]
            
            # Replace email if present
            if "email" in anonymized_participant:
                anonymized_participant["email"] = mapping["email"]
            
            # Update extra_data if present (preserve structure but anonymize)
            if "extra_data" in anonymized_participant:
                anonymized_extra_data = anonymized_participant["extra_data"].copy()
                
                # Anonymize Microsoft Teams data
                if "microsoft_teams" in anonymized_extra_data:
                    ms_teams_data = anonymized_extra_data["microsoft_teams"].copy()
                    # Keep meeting_role (organizer/attendee) but could remove other identifiable info
                    # For now, we keep the structure but the name/email are already anonymized
                    anonymized_extra_data["microsoft_teams"] = ms_teams_data
                
                anonymized_participant["extra_data"] = anonymized_extra_data
            
            anonymized_turn["participant"] = anonymized_participant
        
        # Also replace speaker field if it exists and matches original name
        if "speaker" in anonymized_turn and participant_key in participant_mapping:
            anonymized_turn["speaker"] = participant_mapping[participant_key]["name"]
        
        anonymized_transcript.append(anonymized_turn)
    
    logger.info(f"Transcript anonymization complete: {organizer_counter - 1} organizers, {attendee_counter - 1} attendees")
    
    return anonymized_transcript


def extract_participants(transcript_data: list) -> list:
    """Extract unique participant names from transcript"""
    participants = set()
    for turn in transcript_data:
        speaker = turn.get("speaker")
        if speaker:
            participants.add(speaker)
    return list(participants)


def count_words(transcript_data: list) -> int:
    """Count total words in transcript"""
    total = 0
    for turn in transcript_data:
        words = turn.get("words", [])
        total += len(words)
    return total


async def schedule_urgent_meetings(user_id: str, calendar_id: str) -> None:
    """
    Immediately schedule bots for urgent meetings (starting soon or already in progress)
    
    Time window: 30 minutes ago to 30 minutes from now
    Covers scenario where user creates meeting retroactively (e.g., 9:00-10:00 meeting created at 9:10)
    
    Args:
        user_id: User's email address
        calendar_id: Recall calendar ID that was just synced
    """
    from datetime import timedelta
    from shared.models import BotConfig
    
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=30)  # Meeting started up to 30 min ago
    window_end = now + timedelta(minutes=30)    # Meeting starts within 30 min
    
    meetings_container = get_cosmos_container("recall-meetings")
    
    # Query for urgent meetings that need bot scheduling
    # - Not already scheduled (bot_scheduled = false)
    # - Has meeting URL
    # - Starts between 30 min ago and 30 min from now
    # - Not deleted
    # - Belongs to this user and calendar
    query = f"""
    SELECT * FROM c 
    WHERE c.user_id = '{user_id}'
    AND c.calendar_id = '{calendar_id}'
    AND c.bot_scheduled = false
    AND IS_DEFINED(c.meeting_url)
    AND c.meeting_url != null
    AND c.scheduled_start >= '{window_start.isoformat()}'
    AND c.scheduled_start <= '{window_end.isoformat()}'
    AND c.is_deleted = false
    """
    
    urgent_meetings = list(meetings_container.query_items(
        query,
        enable_cross_partition_query=True
    ))
    
    if not urgent_meetings:
        logger.info(f"No urgent meetings found for user {user_id}, calendar {calendar_id}")
        return
    
    logger.info(f"Found {len(urgent_meetings)} urgent meetings to schedule immediately for user {user_id}")
    
    scheduled_count = 0
    error_count = 0
    
    for meeting in urgent_meetings:
        try:
            meeting_id = meeting.get("meeting_id")
            calendar_event_id = meeting.get("calendar_event_id")
            client_id = meeting.get("client_id")
            meeting_url = meeting.get("meeting_url")
            scheduled_start = meeting.get("scheduled_start")
            
            if not calendar_event_id:
                logger.warning(f"Meeting {meeting_id} has no calendar_event_id, skipping")
                continue
            
            # Build bot configuration
            default_config = BotConfig()
            
            # CRITICAL: Use meeting_url as deduplication_key to prevent duplicate bots
            # If multiple users attend same meeting, only ONE bot should be scheduled
            # meeting_url is unique per meeting regardless of how many users are invited
            deduplication_key = meeting_url if meeting_url else f"{user_id}_{calendar_event_id}"
            
            # Prepare V2 API payload for scheduling bot on calendar event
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
                logger.info(f"URGENT: Bot already existed for meeting {meeting_id}, linking to existing bot_id: {bot_id}")
            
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
            
            scheduled_count += 1
            
            logger.info(f"URGENT: Bot scheduled for meeting {meeting_id} (starts {scheduled_start}), bot_id: {bot_id}, was_existing: {was_existing}")
            
            # Log urgent bot scheduling to Cosmos
            log_info_sync(
                user_id=user_id,
                client_id=client_id,
                message=f"[RECALL] Urgent bot {'linked' if was_existing else 'scheduled'} for meeting starting at {scheduled_start}",
                correlation_id=bot_id,
                meeting_id=meeting_id,
                calendar_event_id=calendar_event_id,
                scheduled_start=scheduled_start,
                was_existing=was_existing
            )
            
            log_structured(
                correlation_id=meeting_id,
                event_type="urgent_bot_scheduled" if not was_existing else "urgent_bot_linked_existing",
                data={
                    "meeting_id": meeting_id,
                    "calendar_event_id": calendar_event_id,
                    "bot_id": bot_id,
                    "user_id": user_id,
                    "scheduled_start": scheduled_start,
                    "scheduled_via": "webhook_immediate",
                    "was_existing": was_existing
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to schedule urgent bot for meeting {meeting.get('meeting_id')}: {e}")
            error_count += 1
            
            # Mark meeting as failed
            meeting["bot_scheduled"] = False
            meeting["bot_status"] = "failed"
            meeting["status"] = "failed"
            meeting["error_message"] = str(e)
            meeting["updated_at"] = datetime.utcnow().isoformat()
            meetings_container.upsert_item(meeting)
            
            # Log error to Cosmos
            log_error_sync(
                user_id=user_id,
                client_id=client_id,
                message=f"[RECALL] Failed to schedule urgent bot for meeting",
                correlation_id=meeting.get("meeting_id"),
                error=e,
                meeting_id=meeting.get("meeting_id"),
                calendar_event_id=meeting.get("calendar_event_id")
            )
    
    logger.info(f"Urgent bot scheduling completed: {scheduled_count} scheduled, {error_count} errors")
