"""
Azure Function: Create Pre-Meeting Questionnaire
POST /recall/prep/questionnaire/{meeting_id}
Creates a questionnaire for participants to fill before a meeting
"""

import azure.functions as func
import logging
import json
from datetime import datetime, timezone
from typing import List, Dict, Any
from shared.utils import get_cosmos_container
from shared.email_service import EmailService

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    Create pre-meeting questionnaire

    Request Body:
    {
        "user_id": "guid",
        "questions": [
            {
                "question_id": "desired_outcomes",
                "question_text": "What outcomes do you hope to achieve in this meeting?",
                "question_type": "text"
            },
            {
                "question_id": "blockers",
                "question_text": "What blockers or challenges should we discuss?",
                "question_type": "text"
            },
            {
                "question_id": "action_items",
                "question_text": "Updates on your previous action items?",
                "question_type": "text"
            }
        ]
    }
    """
    logger.info("[QUESTIONNAIRE] Create questionnaire request received")

    meeting_id = req.route_params.get('meeting_id')

    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            mimetype="application/json",
            status_code=400
        )

    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON body"}),
            mimetype="application/json",
            status_code=400
        )

    user_id = req_body.get('user_id')
    questions = req_body.get('questions', [])

    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id is required"}),
            mimetype="application/json",
            status_code=400
        )

    if not questions:
        return func.HttpResponse(
            json.dumps({"error": "questions array is required"}),
            mimetype="application/json",
            status_code=400
        )

    try:
        # Get meeting details
        meetings_container = get_cosmos_container("recall-meetings")
        meeting = meetings_container.read_item(
            item=meeting_id,
            partition_key=meeting_id
        )

        # Verify user owns the meeting
        if meeting.get('primary_user_id') != user_id and meeting.get('user_id') != user_id:
            return func.HttpResponse(
                json.dumps({"error": "Unauthorized"}),
                mimetype="application/json",
                status_code=403
            )

        # Get or create prep record
        prep_container = get_cosmos_container("recall-meeting-prep")

        try:
            prep_record = prep_container.read_item(
                item=f"prep_{meeting_id}",
                partition_key=meeting_id
            )
        except:
            # Create new prep record
            prep_record = {
                "id": f"prep_{meeting_id}",
                "meeting_id": meeting_id,
                "user_id": user_id,
                "client_id": meeting.get("client_id", "default"),
                "scheduled_start": meeting.get("scheduled_start"),
                "participants": meeting.get("participants", [user_id]),
                "created_at": datetime.now(timezone.utc).isoformat()
            }

        # Add questionnaire
        questionnaire_url = f"https://app.webuildyourai.ai/prep/questionnaire/{meeting_id}"

        prep_record["questionnaire"] = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "sent_at": None,
            "questions": questions,
            "responses": [],
            "aggregated_brief": None,
            "questionnaire_url": questionnaire_url
        }
        prep_record["updated_at"] = datetime.now(timezone.utc).isoformat()

        prep_container.upsert_item(prep_record)

        # Send questionnaire emails to participants
        email_service = EmailService()
        meeting_title = meeting.get("meeting_title", "Your Upcoming Meeting")
        participants = prep_record.get("participants", [])

        sent_count = 0
        for participant_email in participants:
            try:
                success = await email_service.send_questionnaire(
                    recipient_email=participant_email,
                    recipient_name=participant_email.split('@')[0].title(),
                    meeting_title=meeting_title,
                    meeting_id=meeting_id,
                    questionnaire_url=questionnaire_url,
                    scheduled_start=meeting.get("scheduled_start")
                )

                if success:
                    sent_count += 1
                    logger.info(f"[QUESTIONNAIRE] Sent to {participant_email}")
                else:
                    logger.error(f"[QUESTIONNAIRE] Failed to send to {participant_email}")
            except Exception as e:
                logger.error(f"[QUESTIONNAIRE] Error sending to {participant_email}: {e}")

        # Update sent timestamp
        prep_record["questionnaire"]["sent_at"] = datetime.now(timezone.utc).isoformat()
        prep_container.upsert_item(prep_record)

        logger.info(f"[QUESTIONNAIRE] Created for {meeting_id}, sent to {sent_count} participants")

        return func.HttpResponse(
            json.dumps({
                "message": "Questionnaire created successfully",
                "meeting_id": meeting_id,
                "questionnaire_url": questionnaire_url,
                "emails_sent": sent_count,
                "total_participants": len(participants)
            }),
            mimetype="application/json",
            status_code=201
        )

    except Exception as e:
        logger.error(f"[QUESTIONNAIRE] Error creating questionnaire: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            mimetype="application/json",
            status_code=500
        )
