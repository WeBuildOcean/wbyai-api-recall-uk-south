"""
HTTP Trigger: Update User Settings

PATCH /recall/settings/{user_id}

Body (partial update allowed):
{
  "settings": {
    "anonymisation": true
  }
}

Performs deep merge - only updates fields provided
"""

import azure.functions as func
import json
import logging
from datetime import datetime
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


def deep_merge(base: dict, updates: dict) -> dict:
    """Deep merge two dictionaries"""
    result = base.copy()
    
    for key, value in updates.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    
    return result


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_update_settings function triggered')
    
    try:
        # Get user_id from route
        user_id = req.route_params.get('user_id')
        
        if not user_id:
            return func.HttpResponse(
                json.dumps({"error": "user_id is required"}),
                status_code=400,
                mimetype="application/json"
            )
        
        # Parse request body
        req_body = req.get_json()
        
        # Get settings container
        settings_container = get_cosmos_container("recall-settings")
        
        # Get existing settings or create new document if none exist
        try:
            existing_doc = settings_container.read_item(
                item=user_id,
                partition_key=user_id
            )
        except Exception as e:
            if "NotFound" in str(e):
                logger.info(f"No settings found for user {user_id}, creating new settings document")
                existing_doc = {
                    "id": user_id,
                    "user_id": user_id,
                    "client_id": req_body.get("client_id", "default"),
                    "settings": {
                        "email_intelligence": {
                            "enabled": False,
                            "scan_frequency_hours": 12,
                            "mail_read_consented": False
                        }
                    },
                    "created_at": datetime.utcnow().isoformat()
                }
            else:
                raise
        
        # Deep merge settings
        if "settings" in req_body:
            existing_doc["settings"] = deep_merge(
                existing_doc.get("settings", {}),
                req_body["settings"]
            )
        
        # Update client_id if provided
        if "client_id" in req_body:
            existing_doc["client_id"] = req_body["client_id"]
        
        # Update timestamp
        existing_doc["updated_at"] = datetime.utcnow().isoformat()
        
        # Save to Cosmos
        settings_container.upsert_item(existing_doc)
        
        logger.info(f"Settings updated for user {user_id}")
        
        return func.HttpResponse(
            json.dumps(existing_doc),
            status_code=200,
            mimetype="application/json"
        )
        
    except ValueError as e:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON in request body"}),
            status_code=400,
            mimetype="application/json"
        )
    except Exception as e:
        logger.error(f"Error updating settings: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
