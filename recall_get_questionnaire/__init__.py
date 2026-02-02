"""
Azure Function: Get Questionnaire and Responses
GET /recall/prep/questionnaire/{meeting_id}
Retrieves questionnaire details and responses
"""

import azure.functions as func
import logging
import json
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    Get questionnaire and responses

    Query Parameters:
    - user_id: User GUID (required)
    """
    logger.info("[QUESTIONNAIRE-GET] Get questionnaire request received")

    meeting_id = req.route_params.get('meeting_id')
    user_id = req.params.get('user_id')

    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            mimetype="application/json",
            status_code=400
        )

    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id query parameter is required"}),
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

        # Check authorization - user must be meeting owner or participant
        if prep_record.get("user_id") != user_id:
            if user_id not in prep_record.get("participants", []):
                return func.HttpResponse(
                    json.dumps({"error": "Unauthorized"}),
                    mimetype="application/json",
                    status_code=403
                )

        questionnaire = prep_record["questionnaire"]

        # Build response
        response_data = {
            "meeting_id": meeting_id,
            "meeting_title": prep_record.get("meeting_title", "Your Meeting"),
            "scheduled_start": prep_record.get("scheduled_start"),
            "questionnaire": {
                "created_at": questionnaire.get("created_at"),
                "sent_at": questionnaire.get("sent_at"),
                "questions": questionnaire.get("questions", []),
                "questionnaire_url": questionnaire.get("questionnaire_url"),
                "total_responses": len(questionnaire.get("responses", [])),
                "total_participants": len(prep_record.get("participants", [])),
                "aggregated_brief": questionnaire.get("aggregated_brief"),
                "aggregated_at": questionnaire.get("aggregated_at")
            }
        }

        # If user is owner, include all responses
        if prep_record.get("user_id") == user_id:
            response_data["questionnaire"]["responses"] = questionnaire.get("responses", [])
        else:
            # Participants can only see their own response
            user_response = None
            for response in questionnaire.get("responses", []):
                if response.get("participant_email") == user_id:
                    user_response = response
                    break

            if user_response:
                response_data["questionnaire"]["your_response"] = user_response

        logger.info(f"[QUESTIONNAIRE-GET] Retrieved questionnaire for {meeting_id}")

        return func.HttpResponse(
            json.dumps(response_data),
            mimetype="application/json",
            status_code=200
        )

    except Exception as e:
        logger.error(f"[QUESTIONNAIRE-GET] Error retrieving questionnaire: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            mimetype="application/json",
            status_code=500
        )
