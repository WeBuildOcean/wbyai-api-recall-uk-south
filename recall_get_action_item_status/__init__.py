"""
HTTP Trigger: Get Action Item Status

GET /recall/action-items/status/{meeting_id}?user_id=xxx

Returns completion statuses for all action items from a meeting,
including evidence from email intelligence scanning.
"""

import azure.functions as func
import json
import logging

from shared.action_item_status_service import ActionItemStatusService

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info("[GET-ACTION-STATUS] Triggered")

    meeting_id = req.route_params.get("meeting_id")
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required in URL path"}),
            mimetype="application/json",
            status_code=400
        )

    user_id = req.params.get("user_id")
    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id query parameter is required"}),
            mimetype="application/json",
            status_code=400
        )

    try:
        status_service = ActionItemStatusService()
        statuses = await status_service.get_action_item_statuses(meeting_id)

        # Filter to only show statuses belonging to this user
        user_statuses = [
            s for s in statuses
            if s.get("user_id") == user_id
        ]

        # Build summary
        completed = [s for s in user_statuses if s.get("status") == "completed"]
        in_progress = [s for s in user_statuses if s.get("status") == "in_progress"]
        open_items = [s for s in user_statuses if s.get("status") in ("open", "overdue")]

        response_data = {
            "meeting_id": meeting_id,
            "total_items": len(user_statuses),
            "completed_count": len(completed),
            "in_progress_count": len(in_progress),
            "open_count": len(open_items),
            "statuses": user_statuses,
            "last_scanned_at": (
                max(
                    (s.get("last_scanned_at", "") for s in user_statuses),
                    default=None
                )
                if user_statuses else None
            )
        }

        return func.HttpResponse(
            json.dumps(response_data, default=str),
            mimetype="application/json",
            status_code=200
        )

    except Exception as e:
        logger.error(f"[GET-ACTION-STATUS] Failed: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"error": "Internal server error"}),
            mimetype="application/json",
            status_code=500
        )
