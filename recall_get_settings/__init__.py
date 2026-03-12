"""
HTTP Trigger: Get User Settings

GET /recall/settings/{user_id}?client_id={client_id}

Returns user settings for Recall agent including:
- Anonymisation settings
- Email summarisation settings
- Integration settings (Outlook, etc.)
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_get_settings function triggered')
    
    try:
        # Get user_id from route
        user_id = req.route_params.get('user_id')
        
        # Get client_id from query params
        client_id = req.params.get('client_id', 'default')
        
        if not user_id:
            return func.HttpResponse(
                json.dumps({"error": "user_id is required"}),
                status_code=400,
                mimetype="application/json"
            )
        
        # Get settings from Cosmos
        settings_container = get_cosmos_container("recall-settings")
        
        try:
            settings_doc = settings_container.read_item(
                item=user_id,
                partition_key=user_id
            )
            
            logger.info(f"Settings retrieved for user {user_id}")
            
            return func.HttpResponse(
                json.dumps(settings_doc),
                status_code=200,
                mimetype="application/json"
            )
            
        except Exception as e:
            # Settings not found - return defaults so frontend can render
            if "NotFound" in str(e):
                logger.info(f"No settings found for user {user_id}, returning defaults")

                default_doc = {
                    "id": user_id,
                    "user_id": user_id,
                    "client_id": client_id,
                    "settings": {
                        "email_intelligence": {
                            "enabled": False,
                            "scan_frequency_hours": 12,
                            "mail_read_consented": False
                        }
                    },
                    "created_at": None,
                    "updated_at": None
                }

                return func.HttpResponse(
                    json.dumps(default_doc),
                    status_code=200,
                    mimetype="application/json"
                )
            else:
                raise
        
    except Exception as e:
        logger.error(f"Error getting settings: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
