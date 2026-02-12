"""
HTTP Trigger: Get Briefing Pack
Retrieves briefing pack for a specific meeting
"""

import azure.functions as func
import json
import logging
from datetime import datetime, timedelta, timezone
from shared.utils import get_cosmos_container
from shared.meeting_prep_service import MeetingPrepService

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
        prep_container = get_cosmos_container("recall-meeting-prep")
        meetings_container = get_cosmos_container("recall-meetings")

        # Try to fetch existing briefing pack
        try:
            prep_record = prep_container.read_item(
                item=f"prep_{meeting_id}",
                partition_key=meeting_id
            )
            logger.info(f"[GET-BRIEFING] Found existing briefing pack for {meeting_id}")
        except:
            # Briefing pack doesn't exist - generate it on-demand if meeting is within 0-48 hours
            logger.info(f"[GET-BRIEFING] No existing briefing pack, checking if we should generate one")

            # Fetch meeting details
            try:
                meeting = meetings_container.read_item(
                    item=meeting_id,
                    partition_key=meeting_id
                )
            except:
                return func.HttpResponse(
                    json.dumps({"error": "Meeting not found"}),
                    mimetype="application/json",
                    status_code=404
                )

            # Check if meeting is within 0-48 hours
            scheduled_start = meeting.get("scheduled_start")
            if not scheduled_start:
                return func.HttpResponse(
                    json.dumps({"error": "Meeting has no scheduled start time"}),
                    mimetype="application/json",
                    status_code=400
                )

            # Parse scheduled_start (handle both ISO string and datetime)
            if isinstance(scheduled_start, str):
                scheduled_start_dt = datetime.fromisoformat(scheduled_start.replace('Z', '+00:00'))
            else:
                scheduled_start_dt = scheduled_start

            now = datetime.now(timezone.utc)
            hours_until_meeting = (scheduled_start_dt - now).total_seconds() / 3600

            # Only generate if meeting is 0-48 hours away
            if hours_until_meeting < 0:
                return func.HttpResponse(
                    json.dumps({"error": "Meeting has already passed"}),
                    mimetype="application/json",
                    status_code=400
                )

            if hours_until_meeting > 48:
                return func.HttpResponse(
                    json.dumps({
                        "error": "Briefing pack not ready yet",
                        "message": f"Briefing pack will be available 48 hours before the meeting (in {hours_until_meeting - 48:.1f} hours)"
                    }),
                    mimetype="application/json",
                    status_code=404
                )

            # Generate briefing pack on-demand
            logger.info(f"[GET-BRIEFING] Generating briefing pack on-demand for {meeting_id} ({hours_until_meeting:.1f} hours until meeting)")

            prep_service = MeetingPrepService()

            # Get participants (default to meeting owner if not available)
            participants = meeting.get("participants", [meeting.get("user_id")])

            # Generate briefing pack
            briefing_content = await prep_service.generate_briefing_pack(
                meeting_id=meeting_id,
                user_id=meeting.get("user_id"),
                participants=participants,
                scheduled_start=scheduled_start_dt
            )

            # Store the generated briefing pack
            prep_record = {
                "id": f"prep_{meeting_id}",
                "meeting_id": meeting_id,
                "user_id": meeting.get("user_id"),
                "client_id": meeting.get("client_id", "default"),
                "scheduled_start": scheduled_start,
                "participants": participants,
                "briefing_pack": {
                    "generated_at": datetime.utcnow().isoformat(),
                    "sent_at": None,  # Not sent via email, generated on-demand
                    "delivery_status": "on_demand",
                    "content": briefing_content.dict() if hasattr(briefing_content, 'dict') else briefing_content
                },
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat()
            }

            prep_container.upsert_item(prep_record)
            logger.info(f"[GET-BRIEFING] Stored generated briefing pack for {meeting_id}")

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

        # Extract completed action items and intelligence summary from content
        briefing_content = briefing_pack.get("content", {})

        # Return briefing pack content
        response_data = {
            "meeting_id": meeting_id,
            "scheduled_start": prep_record.get("scheduled_start"),
            "participants": prep_record.get("participants", []),
            "briefing_pack": briefing_content,
            "completed_action_items": briefing_content.get("completed_action_items", []),
            "email_intelligence_summary": briefing_content.get("email_intelligence_summary"),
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
