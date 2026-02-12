"""
HTTP Trigger: Create User Settings

POST /recall/settings

Body:
{
  "user_id": "user@example.com",
  "client_id": "WebuildYourAI",
  "settings": {
    "anonymisation": false,
    "email_summarisation": false,
    "integrations": {
      "outlook": {
        "enabled": false,
        "add_follow_up_to_calendar": false,
        "auto_send_summary_email": false,
        "email_recipients": []
      }
    }
  }
}
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_create_settings function triggered')
    
    try:
        # Parse request body
        req_body = req.get_json()
        
        user_id = req_body.get('user_id')
        client_id = req_body.get('client_id', 'default')
        settings = req_body.get('settings', {})
        
        if not user_id:
            return func.HttpResponse(
                json.dumps({"error": "user_id is required"}),
                status_code=400,
                mimetype="application/json"
            )
        
        # Ensure email_intelligence defaults exist
        if "email_intelligence" not in settings:
            settings["email_intelligence"] = {
                "enabled": False,
                "scan_frequency_hours": 12,
                "mail_read_consented": False
            }

        # Create settings document
        settings_doc = {
            "id": user_id,
            "user_id": user_id,
            "client_id": client_id,
            "settings": settings,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }
        
        # Store in Cosmos
        settings_container = get_cosmos_container("recall-settings")
        settings_container.create_item(body=settings_doc)
        
        logger.info(f"Settings created for user {user_id}")
        
        return func.HttpResponse(
            json.dumps(settings_doc),
            status_code=201,
            mimetype="application/json"
        )
        
    except ValueError as e:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON in request body"}),
            status_code=400,
            mimetype="application/json"
        )
    except Exception as e:
        logger.error(f"Error creating settings: {e}", exc_info=True)
        
        # Check if it's a conflict (already exists)
        if "Conflict" in str(e):
            return func.HttpResponse(
                json.dumps({"error": f"Settings already exist for user {user_id}. Use PATCH to update."}),
                status_code=409,
                mimetype="application/json"
            )
        
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
