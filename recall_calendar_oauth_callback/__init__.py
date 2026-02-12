"""
HTTP Trigger: Handle Calendar OAuth Callback (Multi-Tenant Enterprise App)

GET /recall/calendar/oauth/callback?code=xxx&state=xxx

Exchanges authorization code for tokens and creates Recall calendar integration.
This callback receives tokens from any tenant's user who consented to our multi-tenant app.
"""

import azure.functions as func
import json
import logging
import httpx
from datetime import datetime

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_calendar_oauth_callback function triggered')
    
    code = req.params.get('code')
    state = req.params.get('state')
    error = req.params.get('error')
    
    if error:
        return func.HttpResponse(
            f"<html><body><h2>Calendar Connection Failed</h2><p>Error: {error}</p></body></html>",
            status_code=400,
            mimetype="text/html"
        )
    
    if not code or not state:
        return func.HttpResponse(
            "<html><body><h2>Calendar Connection Failed</h2><p>Missing authorization code</p></body></html>",
            status_code=400,
            mimetype="text/html"
        )
    
    try:
        from shared.utils import get_cosmos_container, get_secret, recall_api_request, log_structured
        
        # Find OAuth state document by querying for the state value
        container = get_cosmos_container("recall-users")
        query = f"SELECT * FROM c WHERE c.id = 'oauth_state_{state}'"
        items = list(container.query_items(query, enable_cross_partition_query=True))
        
        if not items:
            return func.HttpResponse(
                "<html><body><h2>Calendar Connection Failed</h2><p>Invalid or expired authorization state</p></body></html>",
                status_code=400,
                mimetype="text/html"
            )
        
        oauth_state_doc = items[0]
        user_id = oauth_state_doc["user_id"]
        client_id = oauth_state_doc["client_id"]
        provider = oauth_state_doc["provider"]
        redirect_uri = oauth_state_doc["redirect_uri"]
        
        # Check expiry
        if datetime.utcnow().timestamp() > oauth_state_doc["expires_at"]:
            return func.HttpResponse(
                "<html><body><h2>Calendar Connection Failed</h2><p>Authorization expired, please try again</p></body></html>",
                status_code=400,
                mimetype="text/html"
            )
        
        # Get our multi-tenant app credentials (same for all users)
        if provider == "google_calendar":
            oauth_client_id = get_secret("GOOGLE-OAUTH-CLIENT-ID")
            oauth_client_secret = get_secret("GOOGLE-OAUTH-CLIENT-SECRET")
            provider_prefix = "google"
            
            # Exchange code for tokens
            async with httpx.AsyncClient() as http_client:
                token_response = await http_client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "code": code,
                        "client_id": oauth_client_id,
                        "client_secret": oauth_client_secret,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code"
                    }
                )
                token_response.raise_for_status()
                tokens = token_response.json()
            
            refresh_token = tokens.get("refresh_token")
            
        else:  # microsoft_outlook
            oauth_client_id = get_secret("RECALL-MS-OAUTH-CLIENT-ID")
            oauth_client_secret = get_secret("RECALL-MS-OAUTH-CLIENT-SECRET")
            provider_prefix = "microsoft"
            
            # Exchange code for tokens (multi-tenant)
            async with httpx.AsyncClient() as http_client:
                token_response = await http_client.post(
                    "https://login.microsoftonline.com/common/oauth2/v2.0/token",
                    data={
                        "code": code,
                        "client_id": oauth_client_id,
                        "client_secret": oauth_client_secret,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code"
                    }
                )
                token_response.raise_for_status()
                tokens = token_response.json()
            
            refresh_token = tokens.get("refresh_token")
        
        if not refresh_token:
            return func.HttpResponse(
                "<html><body><h2>Calendar Connection Failed</h2><p>No refresh token received from provider</p></body></html>",
                status_code=500,
                mimetype="text/html"
            )
        
        # Store Graph API refresh token for email intelligence (Mail.Read scope)
        if provider == "microsoft_outlook" and refresh_token:
            try:
                from shared.email_reader_service import EmailReaderService
                email_reader = EmailReaderService()
                await email_reader.store_graph_refresh_token(user_id, refresh_token)
                logger.info(f"Stored Graph refresh token for email intelligence: {user_id}")
            except Exception as e:
                logger.warning(f"Failed to store Graph refresh token for {user_id}: {e}")

        # Create Recall calendar integration using our app credentials + user's refresh token
        recall_calendar_payload = {
            "oauth_client_id": oauth_client_id,
            "oauth_client_secret": oauth_client_secret,
            "oauth_refresh_token": refresh_token,
            "platform": provider
        }
        
        recall_response = await recall_api_request(
            method="POST",
            endpoint="/api/v2/calendars/",
            json_data=recall_calendar_payload
        )
        
        calendar_id = recall_response.get("id")
        
        # Create provider-specific calendar record ID (allows multiple calendars per user)
        calendar_record_id = f"{provider_prefix}_{user_id}"
        
        # Create or update calendar-specific record
        calendar_doc = {
            "id": calendar_record_id,
            "user_id": user_id,
            "client_id": client_id,
            "calendar_id": calendar_id,
            "calendar_provider": provider,
            "calendar_connected": True,
            "calendar_connected_at": datetime.utcnow().isoformat(),
            "last_full_sync_at": None,  # Not yet synced - will trigger full sync on first timer run
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }
        
        container.upsert_item(calendar_doc)
        
        # Clean up OAuth state (cross-partition delete)
        try:
            container.delete_item(item=f"oauth_state_{state}", partition_key=user_id)
        except:
            pass
        
        log_structured(
            correlation_id=user_id,
            event_type="calendar_connected",
            data={
                "provider": provider,
                "calendar_id": calendar_id,
                "calendar_record_id": calendar_record_id,
                "client_id": client_id,
                "multi_tenant": True
            }
        )
        
        logger.info(f"Calendar connected for {user_id} (client: {client_id}) - provider: {provider}, calendar_id: {calendar_id}, record_id: {calendar_record_id}")
        
        # Trigger immediate calendar sync
        try:
            await sync_calendar_immediately(calendar_doc)
            logger.info(f"Immediate calendar sync completed for {user_id}")
        except Exception as e:
            logger.error(f"Immediate calendar sync failed for {user_id}: {e}")
            # Don't fail the OAuth flow if sync fails
        
        # Success response with redirect to frontend
        frontend_url = "https://app.webuildyourai.ai/assistant/agent?calendar_connected=true"
        
        return func.HttpResponse(
            body=f"""
            <html>
            <head>
                <title>Calendar Connected</title>
                <style>
                    body {{ font-family: Arial, sans-serif; text-align: center; padding: 50px; }}
                    .success {{ color: #28a745; }}
                </style>
            </head>
            <body>
                <h2 class="success">✓ Calendar Connected Successfully!</h2>
                <p>Your {provider.replace('_', ' ').title()} calendar has been linked.</p>
                <p>Redirecting you back to the application...</p>
                <script>
                    setTimeout(function() {{
                        window.location.href = '{frontend_url}';
                    }}, 2000);
                </script>
            </body>
            </html>
            """,
            status_code=200,
            mimetype="text/html"
        )
        
    except httpx.HTTPStatusError as e:
        logger.error(f"Token exchange failed: {e.response.status_code} - {e.response.text}")
        return func.HttpResponse(
            f"<html><body><h2>Calendar Connection Failed</h2><p>Could not authenticate with {provider}</p><p>Error: {e.response.text}</p></body></html>",
            status_code=500,
            mimetype="text/html"
        )
    except Exception as e:
        logger.error(f"OAuth callback failed: {e}")
        return func.HttpResponse(
            f"<html><body><h2>Calendar Connection Failed</h2><p>Error: {str(e)}</p></body></html>",
            status_code=500,
            mimetype="text/html"
        )


async def sync_calendar_immediately(calendar_doc: dict) -> None:
    """
    Immediately sync calendar events after OAuth completion
    Reuses logic from recall_sync_calendar_events timer
    """
    from shared.utils import recall_api_request, get_cosmos_container
    
    user_id = calendar_doc.get("user_id")
    client_id = calendar_doc.get("client_id")
    calendar_id = calendar_doc.get("calendar_id")
    
    if not calendar_id:
        logger.warning(f"Calendar doc missing calendar_id")
        return
    
    # Fetch events from Recall.ai V2 API
    events_response = await recall_api_request(
        method="GET",
        endpoint="/api/v2/calendar-events/",
        params={"calendar_id": calendar_id}
    )
    
    events = events_response.get("results", [])
    
    # Store events in recall-meetings container
    meetings_container = get_cosmos_container("recall-meetings")
    
    events_synced = 0
    
    for event in events:
        event_id = event.get("id")
        meeting_url = event.get("meeting_url")
        
        # Only process events with meeting URLs
        if not meeting_url:
            continue
        
        meeting_id = event_id
        
        # Create meeting document
        meeting_doc = {
            "id": meeting_id,
            "meeting_id": meeting_id,
            "user_id": user_id,
            "client_id": client_id,
            "calendar_event_id": event_id,
            "calendar_id": event.get("calendar_id"),
            "meeting_url": meeting_url,
            "meeting_platform": event.get("meeting_platform"),
            "scheduled_start": event.get("start_time"),
            "scheduled_end": event.get("end_time"),
            "platform": event.get("platform"),
            "platform_id": event.get("platform_id"),
            "ical_uid": event.get("ical_uid"),
            "is_deleted": event.get("is_deleted", False),
            "status": "pending",
            "bot_scheduled": False,
            "bot_id": None,
            "bot_status": None,
            "recall_bots": event.get("bots", []),
            "created_at": event.get("created_at"),
            "updated_at": event.get("updated_at"),
            "synced_at": datetime.utcnow().isoformat()
        }
        
        meetings_container.upsert_item(meeting_doc)
        events_synced += 1
    
    logger.info(f"Immediately synced {events_synced} events for user {user_id}, calendar {calendar_id}")
