"""
HTTP Trigger: Suggest Agenda
Generates AI-powered agenda suggestions for a meeting based on context
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.meeting_prep_service import MeetingPrepService

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    POST /recall/prep/agenda-suggest

    Request body:
    {
        "user_id": "user@example.com",
        "participants": ["user1@example.com", "user2@example.com"],
        "meeting_context": "Optional context about the meeting" (optional)
    }

    Returns:
    {
        "suggested_agenda": ["Item 1", "Item 2", "Item 3"],
        "context": {
            "previous_meetings_count": 3,
            "open_action_items_count": 5,
            "pending_decisions_count": 2
        }
    }
    """
    logger.info('[SUGGEST-AGENDA] recall_suggest_agenda triggered')

    # Parse request body
    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON in request body"}),
            mimetype="application/json",
            status_code=400
        )

    # Validate required fields
    user_id = req_body.get('user_id')
    participants = req_body.get('participants', [])

    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id is required"}),
            mimetype="application/json",
            status_code=400
        )

    if not participants:
        participants = [user_id]  # Default to just the user

    meeting_context = req_body.get('meeting_context', '')

    try:
        logger.info(f"[SUGGEST-AGENDA] Generating agenda for {len(participants)} participants")

        prep_service = MeetingPrepService()

        # Find similar previous meetings
        previous_meetings = await prep_service._find_similar_meetings(
            participants=participants,
            exclude_meeting_id="",
            limit=5
        )

        # Aggregate open action items
        open_action_items = await prep_service._aggregate_open_action_items(
            previous_meetings
        )

        # Extract pending decisions
        pending_decisions = await prep_service._extract_pending_decisions(
            previous_meetings
        )

        # Generate AI-powered agenda suggestions
        suggested_agenda = await prep_service._generate_suggested_agenda(
            previous_meetings,
            open_action_items,
            pending_decisions
        )

        response_data = {
            "suggested_agenda": suggested_agenda,
            "context": {
                "previous_meetings_count": len(previous_meetings),
                "open_action_items_count": len(open_action_items),
                "pending_decisions_count": len(pending_decisions)
            },
            "previous_meetings_summary": [
                {
                    "title": m.get("title"),
                    "date": m.get("date"),
                    "summary": m.get("executive_summary")[:100] + "..." if m.get("executive_summary") else ""
                }
                for m in previous_meetings[:3]
            ]
        }

        logger.info(f"[SUGGEST-AGENDA] Generated {len(suggested_agenda)} agenda items")

        return func.HttpResponse(
            json.dumps(response_data, default=str),
            mimetype="application/json",
            status_code=200
        )

    except Exception as e:
        logger.error(f"[SUGGEST-AGENDA] Failed to generate agenda: {e}", exc_info=True)

        return func.HttpResponse(
            json.dumps({"error": f"Failed to generate agenda: {str(e)}"}),
            mimetype="application/json",
            status_code=500
        )
