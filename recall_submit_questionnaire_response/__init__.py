"""
Azure Function: Submit Questionnaire Response
POST /recall/prep/questionnaire/{meeting_id}/respond
Allows participants to submit questionnaire responses before meeting
"""

import azure.functions as func
import logging
import json
from datetime import datetime, timezone
from typing import Dict, Any
from shared.utils import get_cosmos_container, get_openai_client

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    Submit questionnaire response

    Request Body:
    {
        "participant_email": "user@example.com",
        "responses": {
            "desired_outcomes": "Finalize Q1 priorities and resource allocation",
            "blockers": "Waiting on design mockups from external team",
            "action_items": "API documentation is 80% complete, on track"
        }
    }
    """
    logger.info("[QUESTIONNAIRE-RESPONSE] Submit response request received")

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

    participant_email = req_body.get('participant_email')
    responses = req_body.get('responses', {})

    if not participant_email:
        return func.HttpResponse(
            json.dumps({"error": "participant_email is required"}),
            mimetype="application/json",
            status_code=400
        )

    if not responses:
        return func.HttpResponse(
            json.dumps({"error": "responses object is required"}),
            mimetype="application/json",
            status_code=400
        )

    try:
        # Get prep record
        prep_container = get_cosmos_container("recall-meeting-prep")

        try:
            prep_record = prep_container.read_item(
                item=f"prep_{meeting_id}",
                partition_key=meeting_id
            )
        except:
            return func.HttpResponse(
                json.dumps({"error": "Questionnaire not found"}),
                mimetype="application/json",
                status_code=404
            )

        if "questionnaire" not in prep_record:
            return func.HttpResponse(
                json.dumps({"error": "Questionnaire not found"}),
                mimetype="application/json",
                status_code=404
            )

        # Check if participant is authorized
        participants = prep_record.get("participants", [])
        if participant_email not in participants:
            return func.HttpResponse(
                json.dumps({"error": "Participant not found in meeting"}),
                mimetype="application/json",
                status_code=403
            )

        # Check if participant already responded
        existing_responses = prep_record["questionnaire"].get("responses", [])
        for existing_response in existing_responses:
            if existing_response.get("participant_email") == participant_email:
                return func.HttpResponse(
                    json.dumps({"error": "You have already submitted a response"}),
                    mimetype="application/json",
                    status_code=409
                )

        # Add response
        response = {
            "participant_email": participant_email,
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "responses": responses
        }

        prep_record["questionnaire"]["responses"].append(response)
        prep_record["updated_at"] = datetime.now(timezone.utc).isoformat()

        # Generate aggregated brief using AI if all participants responded
        total_participants = len(participants)
        total_responses = len(prep_record["questionnaire"]["responses"])

        if total_responses >= (total_participants // 2):  # At least 50% responses
            logger.info(f"[QUESTIONNAIRE-RESPONSE] Generating aggregated brief ({total_responses}/{total_participants} responded)")

            aggregated_brief = await generate_aggregated_brief(
                prep_record["questionnaire"]["questions"],
                prep_record["questionnaire"]["responses"]
            )

            prep_record["questionnaire"]["aggregated_brief"] = aggregated_brief
            prep_record["questionnaire"]["aggregated_at"] = datetime.now(timezone.utc).isoformat()

            logger.info(f"[QUESTIONNAIRE-RESPONSE] Aggregated brief generated for {meeting_id}")

        prep_container.upsert_item(prep_record)

        logger.info(f"[QUESTIONNAIRE-RESPONSE] Response submitted by {participant_email} for {meeting_id}")

        return func.HttpResponse(
            json.dumps({
                "message": "Response submitted successfully",
                "meeting_id": meeting_id,
                "participant_email": participant_email,
                "responses_received": total_responses,
                "total_participants": total_participants
            }),
            mimetype="application/json",
            status_code=201
        )

    except Exception as e:
        logger.error(f"[QUESTIONNAIRE-RESPONSE] Error submitting response: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            mimetype="application/json",
            status_code=500
        )


async def generate_aggregated_brief(questions: list, responses: list) -> str:
    """
    Use AI to generate aggregated brief from all questionnaire responses

    Args:
        questions: List of questionnaire questions
        responses: List of participant responses

    Returns:
        Aggregated brief as string
    """
    try:
        openai_client = get_openai_client()

        # Build context for AI
        context = "# Pre-Meeting Questionnaire Responses\n\n"

        for response in responses:
            participant = response.get("participant_email", "Unknown").split('@')[0]
            context += f"## {participant}'s Responses\n\n"

            for question in questions:
                question_id = question.get("question_id")
                question_text = question.get("question_text")
                answer = response.get("responses", {}).get(question_id, "No response")

                context += f"**Q: {question_text}**\n"
                context += f"A: {answer}\n\n"

        context += "\n\nPlease analyze these responses and create a comprehensive brief that:\n"
        context += "1. Summarizes common themes and priorities\n"
        context += "2. Identifies key blockers or challenges mentioned\n"
        context += "3. Highlights areas of alignment or disagreement\n"
        context += "4. Suggests discussion points for the meeting\n\n"
        context += "Keep the brief concise (2-3 paragraphs maximum)."

        response = await openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert meeting facilitator. Analyze questionnaire responses and create actionable meeting briefs."
                },
                {
                    "role": "user",
                    "content": context
                }
            ],
            temperature=0.7,
            max_tokens=500
        )

        brief = response.choices[0].message.content.strip()

        logger.info(f"[QUESTIONNAIRE-RESPONSE] AI brief generated successfully")

        return brief

    except Exception as e:
        logger.error(f"[QUESTIONNAIRE-RESPONSE] Error generating brief: {e}")
        return "Unable to generate aggregated brief at this time."
