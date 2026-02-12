"""
HTTP Trigger: Initiate Calendar OAuth Flow (Multi-Tenant Enterprise App)

POST /recall/calendar/oauth/init
Body:
{
    "user_id": "user@example.com",
    "client_id": "OrgID",
    "provider": "google_calendar" | "microsoft_outlook"
}

Returns OAuth authorization URL for user to complete in browser.
Uses our central multi-tenant OAuth app registered in Azure AD and Google Cloud.
User authenticates with their own account and consents to our app accessing their calendar.
"""

import azure.functions as func
import json
import logging
from urllib.parse import urlencode

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_calendar_oauth_init function triggered')
    
    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON body"}),
            status_code=400,
            mimetype="application/json"
        )
    
    user_id = req_body.get("user_id")
    client_id = req_body.get("client_id")
    provider = req_body.get("provider")  # google_calendar or microsoft_outlook
    
    if not user_id or not client_id or not provider:
        return func.HttpResponse(
            json.dumps({"error": "user_id, client_id, and provider are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    if provider not in ["google_calendar", "microsoft_outlook"]:
        return func.HttpResponse(
            json.dumps({"error": "provider must be google_calendar or microsoft_outlook"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container, get_secret
        from datetime import datetime
        import uuid
        
        state = str(uuid.uuid4())
        
        # Fixed redirect URI for our enterprise app
        redirect_uri = "https://recall-uksouth.azurewebsites.net/recall/calendar/oauth/callback"
        
        # Store OAuth state in Cosmos DB (partition key = user_id)
        container = get_cosmos_container("recall-users")
        oauth_state_doc = {
            "id": f"oauth_state_{state}",
            "user_id": user_id,  # Partition key
            "client_id": client_id,
            "state": state,
            "provider": provider,
            "redirect_uri": redirect_uri,
            "created_at": datetime.utcnow().isoformat(),
            "expires_at": (datetime.utcnow().timestamp() + 600)  # 10 min expiry
        }
        container.upsert_item(oauth_state_doc)
        
        # Use our multi-tenant enterprise app credentials (same for all users)
        if provider == "google_calendar":
            oauth_client_id = get_secret("GOOGLE-OAUTH-CLIENT-ID")
            
            auth_params = {
                "client_id": oauth_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "https://www.googleapis.com/auth/calendar.events.readonly https://www.googleapis.com/auth/userinfo.email",
                "state": state,
                "access_type": "offline",
                "prompt": "consent"
            }
            auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(auth_params)}"
            
        else:  # microsoft_outlook
            oauth_client_id = get_secret("RECALL-MS-OAUTH-CLIENT-ID")
            
            # Multi-tenant: use /common endpoint so any org can authenticate
            auth_params = {
                "client_id": oauth_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "Calendars.Read Mail.Read offline_access",
                "state": state
            }
            auth_url = f"https://login.microsoftonline.com/common/oauth2/v2.0/authorize?{urlencode(auth_params)}"
        
        logger.info(f"OAuth init for {provider} - user: {user_id}, client: {client_id}, state: {state}")
        
        return func.HttpResponse(
            json.dumps({
                "authorization_url": auth_url,
                "state": state,
                "provider": provider
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to initialize OAuth: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
