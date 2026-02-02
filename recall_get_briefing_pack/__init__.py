"""
HTTP Trigger: Get Briefing Pack
Retrieves briefing pack for a specific meeting
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    GET /recall/prep/briefing/{meeting_id}

    Query parameters:
    - user_id: User's email address (required for authorization)

    Returns briefing pack content including:
    - Previous meetings with same participants
    - Open action items
    - Pending decisions
    - Suggested agenda
    - Smart scheduling suggestions
    """
    logger.info('[GET-BRIEFING] recall_get_briefing_pack triggered')

    # Get meeting_id from route parameters
    meeting_id = req.route_params.get('meeting_id')
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required in URL path"}),
            mimetype="application/json",
            status_code=400
        )

    # Get user_id from query parameters for authorization
    user_id = req.params.get('user_id')
    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id query parameter is required"}),
            mimetype="application/json",
            status_code=400
        )

    try:
        # Fetch briefing pack from recall-meeting-prep container
        prep_container = get_cosmos_container("recall-meeting-prep")

        prep_record = prep_container.read_item(
            item=f"prep_{meeting_id}",
            partition_key=meeting_id
        )

        # Verify user has access to this briefing
        if prep_record.get("user_id") != user_id:
            # Check if user is in participants list
            participants = prep_record.get("participants", [])
            if user_id not in participants:
                logger.warning(f"[GET-BRIEFING] Unauthorized access attempt by {user_id} for meeting {meeting_id}")
                return func.HttpResponse(
                    json.dumps({"error": "Unauthorized: You don't have access to this briefing pack"}),
                    mimetype="application/json",
                    status_code=403
                )

        briefing_pack = prep_record.get("briefing_pack", {})

        if not briefing_pack:
            return func.HttpResponse(
                json.dumps({"error": "Briefing pack not generated yet"}),
                mimetype="application/json",
                status_code=404
            )

        # Return briefing pack content
        response_data = {
            "meeting_id": meeting_id,
            "scheduled_start": prep_record.get("scheduled_start"),
            "participants": prep_record.get("participants", []),
            "briefing_pack": briefing_pack.get("content", {}),
            "generated_at": briefing_pack.get("generated_at"),
            "sent_at": briefing_pack.get("sent_at"),
            "delivery_status": briefing_pack.get("delivery_status")
        }

        logger.info(f"[GET-BRIEFING] Successfully retrieved briefing pack for meeting {meeting_id}")

        return func.HttpResponse(
            json.dumps(response_data, default=str),
            mimetype="application/json",
            status_code=200
        )

    except Exception as e:
        logger.error(f"[GET-BRIEFING] Failed to retrieve briefing pack: {e}", exc_info=True)

        # Check if it's a not found error
        if "not found" in str(e).lower() or "does not exist" in str(e).lower():
            return func.HttpResponse(
                json.dumps({"error": "Briefing pack not found for this meeting"}),
                mimetype="application/json",
                status_code=404
            )

        return func.HttpResponse(
            json.dumps({"error": f"Internal server error: {str(e)}"}),
            mimetype="application/json",
            status_code=500
        )
