"""
Timer Trigger: Scan Email Completions
Runs at 06:00 and 18:00 UTC daily to detect action item completions via email intelligence.

For each user with email_intelligence.enabled = true:
- Finds meetings with open action items (last 30 days)
- Fetches relevant participant emails via Microsoft Graph API
- Runs AI completion detection agent
- Stores results in recall-action-item-status container
"""

import azure.functions as func
import logging
from datetime import datetime, timezone

from shared.utils import get_cosmos_container
from shared.action_item_status_service import ActionItemStatusService

logger = logging.getLogger(__name__)


async def main(timer: func.TimerRequest) -> None:
    """Timer-triggered function to scan emails for action item completions"""
    utc_timestamp = datetime.now(timezone.utc).isoformat()
    logger.info(f"[EMAIL-SCAN-TIMER] Started at {utc_timestamp}")

    if timer.past_due:
        logger.warning("[EMAIL-SCAN-TIMER] Timer is running late!")

    # Find users with email intelligence enabled
    settings_container = get_cosmos_container("recall-settings")

    try:
        enabled_users = list(settings_container.query_items(
            query="""
            SELECT c.user_id, c.settings
            FROM c
            WHERE c.settings.email_intelligence.enabled = true
            AND c.settings.email_intelligence.mail_read_consented = true
            """,
            enable_cross_partition_query=True
        ))
    except Exception as e:
        logger.error(f"[EMAIL-SCAN-TIMER] Failed to query enabled users: {e}")
        return

    logger.info(f"[EMAIL-SCAN-TIMER] Found {len(enabled_users)} users with email intelligence enabled")

    if not enabled_users:
        logger.info("[EMAIL-SCAN-TIMER] No users to process")
        return

    status_service = ActionItemStatusService()
    total_scanned = 0
    total_errors = 0

    for user_doc in enabled_users:
        user_id = user_doc.get("user_id")

        try:
            logger.info(f"[EMAIL-SCAN-TIMER] Processing user {user_id}")
            result = await status_service.bulk_scan_for_user(user_id)
            total_scanned += result.get("scanned", 0)
            total_errors += result.get("errors", 0)

        except Exception as e:
            logger.error(
                f"[EMAIL-SCAN-TIMER] Failed to scan for user {user_id}: {e}",
                exc_info=True
            )
            total_errors += 1

    logger.info(
        f"[EMAIL-SCAN-TIMER] Completed: "
        f"{len(enabled_users)} users, {total_scanned} meetings scanned, "
        f"{total_errors} errors"
    )
