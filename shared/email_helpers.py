"""
Email helper functions for post-meeting automation
Handles participant email sending with personalization
"""

import logging
from typing import List, Dict, Any
from shared.email_service import EmailService
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def send_post_meeting_emails(
    meeting_id: str,
    participants: List[Dict[str, Any]],
    email_summary: Dict[str, Any],
    meeting_title: str = "Your Meeting"
):
    """
    Send post-meeting summary emails to all participants

    Args:
        meeting_id: Meeting identifier
        participants: List of participant dicts with name, email, role
        email_summary: Output from email_summary_writer agent
        meeting_title: Title of the meeting

    This function:
    1. Initializes email service
    2. Checks user settings for each participant
    3. Personalizes action items per participant
    4. Sends email to each participant
    5. Tracks delivery
    """
    if not email_summary:
        logger.warning(f"[EMAIL-HELPER] No email summary provided for meeting {meeting_id}")
        return

    if not participants:
        logger.warning(f"[EMAIL-HELPER] No participants provided for meeting {meeting_id}")
        return

    logger.info(f"[EMAIL-HELPER] Sending post-meeting emails to {len(participants)} participant(s) for meeting {meeting_id}")

    email_service = EmailService()
    settings_container = get_cosmos_container("recall-settings")

    sent_count = 0
    failed_count = 0
    skipped_count = 0

    for participant in participants:
        participant_email = participant.get("email")
        participant_name = participant.get("name", "there")

        if not participant_email:
            logger.warning(f"[EMAIL-HELPER] Participant {participant_name} has no email, skipping")
            skipped_count += 1
            continue

        # Check user settings for this participant
        try:
            user_settings = settings_container.read_item(
                item=participant_email,
                partition_key=participant_email
            )

            # Check if post-meeting emails are enabled
            settings = user_settings.get("settings", {})
            post_meeting_settings = settings.get("post_meeting_emails", {})

            if not post_meeting_settings.get("enabled", True):
                logger.info(f"[EMAIL-HELPER] Post-meeting emails disabled for {participant_email}, skipping")
                skipped_count += 1
                continue

            personalize = post_meeting_settings.get("personalize_action_items", True)

        except Exception as e:
            # User has no settings, use defaults (send email with personalization)
            logger.info(f"[EMAIL-HELPER] No settings found for {participant_email}, using defaults: {e}")
            personalize = True

        # Personalize email summary for this participant
        personalized_summary = personalize_email_summary(
            summary=email_summary,
            participant_email=participant_email,
            participant_name=participant_name,
            should_personalize=personalize
        )

        # Send email
        try:
            success = await email_service.send_post_meeting_summary(
                recipient_email=participant_email,
                recipient_name=participant_name,
                meeting_title=meeting_title,
                summary_content=personalized_summary,
                meeting_id=meeting_id
            )

            if success:
                logger.info(f"[EMAIL-HELPER] Post-meeting email sent to {participant_email}")
                sent_count += 1
            else:
                logger.error(f"[EMAIL-HELPER] Failed to send email to {participant_email}")
                failed_count += 1

        except Exception as e:
            logger.error(f"[EMAIL-HELPER] Error sending email to {participant_email}: {e}", exc_info=True)
            failed_count += 1

    logger.info(
        f"[EMAIL-HELPER] Post-meeting email batch complete for meeting {meeting_id}: "
        f"{sent_count} sent, {failed_count} failed, {skipped_count} skipped"
    )


def personalize_email_summary(
    summary: Dict[str, Any],
    participant_email: str,
    participant_name: str,
    should_personalize: bool = True
) -> Dict[str, Any]:
    """
    Personalize email summary for a specific participant

    Args:
        summary: Email summary from email_summary_writer agent
        participant_email: Participant's email address
        participant_name: Participant's display name
        should_personalize: Whether to filter action items

    Returns:
        Personalized email summary dict

    Personalization includes:
    1. Update greeting with participant's name
    2. Filter action items to show only:
       - Items assigned to this participant (by name or email)
       - Unassigned items (everyone should see these)
    """
    personalized = summary.copy()

    # Update greeting
    personalized["greeting"] = f"Hi {participant_name},"

    # Personalize action items if enabled
    if should_personalize:
        original_action_items = summary.get("action_items", [])

        if original_action_items:
            filtered_items = []

            for item in original_action_items:
                assignee = item.get("assignee", "").lower()

                # Include if:
                # 1. Assigned to this participant (by name or email)
                # 2. Unassigned (everyone should be aware)
                if (
                    assignee == "unassigned" or
                    assignee == "" or
                    participant_name.lower() in assignee or
                    participant_email.lower() in assignee
                ):
                    filtered_items.append(item)

            personalized["action_items"] = filtered_items

            logger.info(
                f"[EMAIL-HELPER] Personalized action items for {participant_name}: "
                f"{len(filtered_items)} of {len(original_action_items)} items"
            )
        else:
            personalized["action_items"] = []
    else:
        # No personalization - show all action items
        personalized["action_items"] = summary.get("action_items", [])

    return personalized


def check_email_delivery_status(meeting_id: str) -> Dict[str, Any]:
    """
    Check email delivery status for a meeting

    Args:
        meeting_id: Meeting identifier

    Returns:
        Dict with delivery statistics
    """
    try:
        delivery_container = get_cosmos_container("recall-email-delivery")

        query = f"""
        SELECT * FROM c
        WHERE c.meeting_id = '{meeting_id}'
        AND c.email_type = 'post_meeting_summary'
        """

        delivery_records = list(delivery_container.query_items(
            query,
            enable_cross_partition_query=True
        ))

        stats = {
            "total": len(delivery_records),
            "sent": 0,
            "failed": 0,
            "pending": 0
        }

        for record in delivery_records:
            status = record.get("delivery_status", "pending")
            if status == "sent":
                stats["sent"] += 1
            elif status == "failed":
                stats["failed"] += 1
            else:
                stats["pending"] += 1

        return stats

    except Exception as e:
        logger.error(f"[EMAIL-HELPER] Failed to check delivery status: {e}")
        return {"total": 0, "sent": 0, "failed": 0, "pending": 0, "error": str(e)}
