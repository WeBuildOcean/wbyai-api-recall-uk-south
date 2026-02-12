"""
Timer Trigger: Send Briefing Packs
Runs daily to send 24-hour advance briefing packs for upcoming meetings
"""

import azure.functions as func
import logging
from datetime import datetime, timedelta, timezone
from shared.meeting_prep_service import MeetingPrepService
from shared.email_service import EmailService
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(timer: func.TimerRequest) -> None:
    """
    Timer-triggered function to send briefing packs 24 hours before meetings

    Schedule: Daily at 10:00 AM UTC (0 0 10 * * *)
    Finds meetings starting in 24-30 hours and sends briefing packs
    """
    utc_timestamp = datetime.utcnow().isoformat()
    logger.info(f'[BRIEFING-TIMER] recall_send_briefing_packs timer trigger started at {utc_timestamp}')

    if timer.past_due:
        logger.warning('[BRIEFING-TIMER] Timer is running late!')

    # Calculate time window: meetings starting in 24-30 hours
    now = datetime.now(timezone.utc)
    window_start = now + timedelta(hours=24)
    window_end = now + timedelta(hours=30)  # 6-hour buffer to catch all

    logger.info(f"[BRIEFING-TIMER] Looking for meetings between {window_start.isoformat()} and {window_end.isoformat()}")

    meetings_container = get_cosmos_container("recall-meetings")

    # Query for upcoming meetings in the window
    # Include both 'scheduled' and 'pending' status (pending = bot not yet scheduled)
    query = f"""
    SELECT *
    FROM c
    WHERE (c.status = 'scheduled' OR c.status = 'pending')
    AND c.scheduled_start >= '{window_start.isoformat()}'
    AND c.scheduled_start <= '{window_end.isoformat()}'
    """

    try:
        upcoming_meetings = list(meetings_container.query_items(
            query,
            enable_cross_partition_query=True
        ))
    except Exception as e:
        logger.error(f"[BRIEFING-TIMER] Failed to query meetings: {e}")
        return

    logger.info(f"[BRIEFING-TIMER] Found {len(upcoming_meetings)} meetings in 24-hour window")

    if not upcoming_meetings:
        logger.info("[BRIEFING-TIMER] No meetings to process")
        return

    prep_service = MeetingPrepService()
    email_service = EmailService()
    prep_container = get_cosmos_container("recall-meeting-prep")
    settings_container = get_cosmos_container("recall-settings")

    sent_count = 0
    error_count = 0
    skipped_count = 0

    for meeting in upcoming_meetings:
        try:
            meeting_id = meeting.get("meeting_id")
            user_id = meeting.get("user_id")
            scheduled_start = meeting.get("scheduled_start")
            meeting_title = meeting.get("meeting_title", "Your Upcoming Meeting")

            logger.info(f"[BRIEFING-TIMER] Processing meeting {meeting_id} for user {user_id}")

            # Check if briefing already sent
            try:
                prep_record = prep_container.read_item(
                    item=f"prep_{meeting_id}",
                    partition_key=meeting_id
                )
                if prep_record.get("briefing_pack", {}).get("sent_at"):
                    logger.info(f"[BRIEFING-TIMER] Briefing already sent for {meeting_id}, skipping")
                    skipped_count += 1
                    continue
            except:
                pass  # No prep record yet, proceed

            # Check user settings
            try:
                user_settings = settings_container.read_item(
                    item=user_id,
                    partition_key=user_id
                )

                settings = user_settings.get("settings", {})
                prep_settings = settings.get("meeting_prep", {})

                if not prep_settings.get("enabled", False):
                    logger.info(f"[BRIEFING-TIMER] Meeting prep disabled for user {user_id}, skipping")
                    skipped_count += 1
                    continue

                email_notifications = prep_settings.get("email_notifications", True)
                if not email_notifications:
                    logger.info(f"[BRIEFING-TIMER] Email notifications disabled for user {user_id}, skipping")
                    skipped_count += 1
                    continue

            except:
                # No settings found - skip to be safe
                logger.warning(f"[BRIEFING-TIMER] No settings found for user {user_id}, skipping meeting")
                skipped_count += 1
                continue

            # Get participants (start with user, will be enhanced when we get from calendar)
            participants = [user_id]

            # TODO: Extract participants from calendar event
            # For now, use the meeting organizer

            # Parse scheduled start
            try:
                if isinstance(scheduled_start, str):
                    scheduled_start_dt = datetime.fromisoformat(scheduled_start.replace('Z', '+00:00'))
                else:
                    scheduled_start_dt = scheduled_start
            except Exception as e:
                logger.error(f"[BRIEFING-TIMER] Invalid scheduled_start format for {meeting_id}: {e}")
                error_count += 1
                continue

            # Trigger fresh email scan if user has email intelligence enabled and scan is stale
            try:
                email_intel_settings = settings.get("email_intelligence", {})
                if (
                    email_intel_settings.get("enabled")
                    and email_intel_settings.get("mail_read_consented")
                ):
                    from shared.action_item_status_service import ActionItemStatusService
                    status_service = ActionItemStatusService()
                    await status_service.bulk_scan_for_user(user_id)
                    logger.info(f"[BRIEFING-TIMER] Email intelligence scan completed for {user_id}")
            except Exception as scan_err:
                logger.warning(f"[BRIEFING-TIMER] Email scan failed for {user_id}: {scan_err}")

            # Generate briefing pack
            logger.info(f"[BRIEFING-TIMER] Generating briefing pack for {meeting_id}")

            try:
                briefing_content = await prep_service.generate_briefing_pack(
                    meeting_id=meeting_id,
                    user_id=user_id,
                    participants=participants,
                    scheduled_start=scheduled_start_dt
                )
            except Exception as e:
                logger.error(f"[BRIEFING-TIMER] Failed to generate briefing pack for {meeting_id}: {e}", exc_info=True)
                error_count += 1
                continue

            # Send email to each participant
            for participant_email in participants:
                try:
                    # Get participant name (default to email)
                    participant_name = participant_email.split('@')[0].title()

                    success = await email_service.send_briefing_pack(
                        recipient_email=participant_email,
                        recipient_name=participant_name,
                        meeting_title=meeting_title,
                        briefing_content=briefing_content.dict(),
                        meeting_id=meeting_id
                    )

                    if success:
                        logger.info(f"[BRIEFING-TIMER] Briefing pack sent to {participant_email}")
                    else:
                        logger.error(f"[BRIEFING-TIMER] Failed to send briefing to {participant_email}")

                except Exception as e:
                    logger.error(f"[BRIEFING-TIMER] Error sending briefing to {participant_email}: {e}", exc_info=True)

            # Store prep record
            prep_record = {
                "id": f"prep_{meeting_id}",
                "meeting_id": meeting_id,
                "user_id": user_id,
                "client_id": meeting.get("client_id", "default"),
                "scheduled_start": scheduled_start,
                "participants": participants,
                "briefing_pack": {
                    "generated_at": datetime.utcnow().isoformat(),
                    "sent_at": datetime.utcnow().isoformat(),
                    "delivery_status": "sent",
                    "content": briefing_content.dict()
                },
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat()
            }

            prep_container.upsert_item(prep_record)
            sent_count += 1

            logger.info(f"[BRIEFING-TIMER] Successfully processed meeting {meeting_id}")

        except Exception as e:
            logger.error(f"[BRIEFING-TIMER] Failed to process meeting {meeting.get('meeting_id')}: {e}", exc_info=True)
            error_count += 1

    logger.info(
        f"[BRIEFING-TIMER] Briefing pack delivery completed: "
        f"{sent_count} sent, {skipped_count} skipped, {error_count} errors"
    )
