"""
HTTP Trigger: Trigger Email Scan

POST /recall/action-items/scan
Body: {"user_id": "...", "meeting_id": "..."}

Manual/on-demand trigger for email intelligence scanning.
Scans a specific meeting or all meetings for a user.
"""

import azure.functions as func
import json
import logging

from shared.utils import get_cosmos_container
from shared.action_item_status_service import ActionItemStatusService

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info("[TRIGGER-SCAN] Triggered")

    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON body"}),
            mimetype="application/json",
            status_code=400
        )

    user_id = req_body.get("user_id")
    meeting_id = req_body.get("meeting_id")

    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id is required"}),
            mimetype="application/json",
            status_code=400
        )

    # Verify user has email intelligence enabled
    try:
        settings_container = get_cosmos_container("recall-settings")
        user_settings = settings_container.read_item(
            item=user_id,
            partition_key=user_id
        )
        email_intel = user_settings.get("settings", {}).get("email_intelligence", {})

        if not email_intel.get("enabled"):
            return func.HttpResponse(
                json.dumps({"error": "Email intelligence is not enabled for this user"}),
                mimetype="application/json",
                status_code=403
            )

        if not email_intel.get("mail_read_consented"):
            return func.HttpResponse(
                json.dumps({
                    "error": "Mail.Read consent not granted",
                    "message": "User must re-authorize with Mail.Read permission"
                }),
                mimetype="application/json",
                status_code=403
            )

    except Exception as e:
        if "NotFound" in str(e) or "not found" in str(e).lower():
            return func.HttpResponse(
                json.dumps({"error": "User settings not found"}),
                mimetype="application/json",
                status_code=404
            )
        raise

    try:
        status_service = ActionItemStatusService()

        if meeting_id:
            # Scan specific meeting
            results = await status_service.scan_and_update_action_items(
                user_id=user_id,
                meeting_id=meeting_id
            )
            response_data = {
                "meeting_id": meeting_id,
                "items_scanned": len(results),
                "results": results
            }
        else:
            # Bulk scan all meetings for user
            summary = await status_service.bulk_scan_for_user(user_id)
            response_data = summary

        return func.HttpResponse(
            json.dumps(response_data, default=str),
            mimetype="application/json",
            status_code=200
        )

    except Exception as e:
        logger.error(f"[TRIGGER-SCAN] Failed: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"error": "Email scan failed"}),
            mimetype="application/json",
            status_code=500
        )
