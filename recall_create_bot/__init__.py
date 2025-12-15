"""
HTTP Trigger: Create Recall.ai Bot (On-demand or Scheduled)

POST /api/recall/bot
Body:
{
    "user_email": "user@example.com",
    "meeting_url": "https://meet.google.com/xxx-yyyy-zzz",
    "meeting_platform": "google_meet",
    "join_at": "2025-10-21T10:00:00Z" (optional, for scheduled join),
    "bot_config": {} (optional overrides)
}
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import recall_api_request, get_cosmos_container, log_structured, check_user_credits
from shared.models import MeetingRecord, BotConfig

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_create_bot function triggered')
    
    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON body"}),
            status_code=400,
            mimetype="application/json"
        )
    
    user_email = req_body.get("user_email")
    user_id = req_body.get("user_id")  # Azure B2C GUID
    client_id = req_body.get("client_id", "WebuildYourAI")
    meeting_url = req_body.get("meeting_url")
    meeting_platform = req_body.get("meeting_platform", "unknown")
    join_at = req_body.get("join_at")  # Optional ISO datetime
    bot_config_override = req_body.get("bot_config", {})
    
    if not user_email or not meeting_url or not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_email, user_id, and meeting_url are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    # Check user credits before proceeding
    has_credits, balance_usd, credit_message = await check_user_credits(user_id)
    
    if not has_credits:
        logger.warning(f"[RECALL] Credit check failed for user {user_id}: {credit_message}")
        return func.HttpResponse(
            json.dumps({
                "error": "Insufficient credits",
                "message": credit_message,
                "balance_usd": balance_usd
            }),
            status_code=402,  # Payment Required
            mimetype="application/json"
        )
    
    logger.info(f"[RECALL] Credit check passed for user {user_id}: ${balance_usd:.2f} USD available")
    
    try:
        # Build bot configuration
        default_config = BotConfig()
        
        bot_payload = {
            "meeting_url": meeting_url,
            "bot_name": bot_config_override.get("bot_name", default_config.bot_name),
            "recording_mode": bot_config_override.get("recording_mode", default_config.recording_mode),
            "automatic_leave": bot_config_override.get("automatic_leave", default_config.automatic_leave),
            "transcription_options": bot_config_override.get(
                "transcription_options",
                default_config.transcription_config
            )
        }
        
        # Add join_at if provided (for scheduled bot)
        if join_at:
            bot_payload["join_at"] = join_at
        
        # Call Recall.ai Create Bot API
        response = await recall_api_request(
            method="POST",
            endpoint="/api/v1/bot",
            json_data=bot_payload
        )
        
        bot_id = response.get("id")
        
        # Generate meeting_id
        meeting_id = f"meeting_{user_email}_{datetime.utcnow().timestamp()}"
        
        # Store meeting record in Cosmos DB
        meeting_record = MeetingRecord(
            id=meeting_id,
            meeting_id=meeting_id,
            user_email=user_email,
            bot_id=bot_id,
            meeting_url=meeting_url,
            meeting_platform=meeting_platform,
            scheduled_start=datetime.fromisoformat(join_at.replace("Z", "+00:00")) if join_at else None,
            status="scheduled" if join_at else "in_progress",
            bot_status=response.get("status")
        )
        
        container = get_cosmos_container("recall-meetings")
        container.upsert_item(meeting_record.dict(by_alias=True))
        
        log_structured(
            correlation_id=meeting_id,
            event_type="bot_created",
            data={
                "bot_id": bot_id,
                "user_email": user_email,
                "meeting_platform": meeting_platform
            }
        )
        
        return func.HttpResponse(
            json.dumps({
                "message": "Bot created successfully",
                "bot_id": bot_id,
                "meeting_id": meeting_id,
                "status": response.get("status")
            }),
            status_code=201,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to create bot: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
