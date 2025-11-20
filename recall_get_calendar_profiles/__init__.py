"""
recall_get_calendar_profiles - HTTP GET endpoint
Retrieves calendar sync profiles for a user from Cosmos DB recall-users container.
"""

import logging
import json
import azure.functions as func
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    GET /api/calendar-profiles/{user_id}?client_id=xxx
    
    Returns all calendar sync profiles for the specified user from the recall-users container.
    Now supports multiple calendars (Google and Microsoft) per user.
    
    Response:
    {
      "user_id": "user@example.com",
      "profiles": [
        {
          "calendar_id": "cal_123",
          "platform": "google_calendar",
          "is_active": true,
          "created_at": "2025-01-15T10:30:00Z",
          "last_synced": "2025-11-04T08:00:00Z"
        },
        {
          "calendar_id": "cal_456",
          "platform": "microsoft_outlook",
          "is_active": true,
          "created_at": "2025-01-20T14:00:00Z",
          "last_synced": "2025-11-04T09:00:00Z"
        }
      ],
      "count": 2
    }
    """
    logger.info('recall_get_calendar_profiles function triggered')
    
    correlation_id = req.headers.get("x-correlation-id", "unknown")
    user_id = req.route_params.get("user_id")
    client_id = req.params.get("client_id")
    
    logger.info(json.dumps({
        "event": "get_calendar_profiles_start",
        "correlation_id": correlation_id,
        "user_id": user_id,
        "client_id": client_id
    }))
    
    if not user_id or not client_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id and client_id are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Connect to Cosmos DB using shared utility
        container = get_cosmos_container("recall-users")
        
        # Query for all calendar records for this user (google_ and microsoft_ prefixed)
        query = f"""
        SELECT * FROM c 
        WHERE c.user_id = '{user_id}' 
        AND c.client_id = '{client_id}'
        AND (c.id = 'google_{user_id}' OR c.id = 'microsoft_{user_id}')
        """
        
        items = list(container.query_items(
            query=query,
            enable_cross_partition_query=True
        ))
        
        if not items:
            logger.info(json.dumps({
                "event": "no_calendars_found",
                "correlation_id": correlation_id,
                "user_id": user_id
            }))
            
            return func.HttpResponse(
                json.dumps({
                    "user_id": user_id,
                    "profiles": [],
                    "count": 0
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # Build profiles from calendar records
        profiles = []
        
        for calendar_doc in items:
            if calendar_doc.get("calendar_connected"):
                profile = {
                    "record_id": calendar_doc.get("id"),
                    "calendar_id": calendar_doc.get("calendar_id"),
                    "platform": calendar_doc.get("calendar_provider"),
                    "is_active": calendar_doc.get("calendar_connected", False),
                    "created_at": calendar_doc.get("calendar_connected_at"),
                    "last_synced": calendar_doc.get("updated_at")
                }
                profiles.append(profile)
        
        logger.info(json.dumps({
            "event": "get_calendar_profiles_success",
            "correlation_id": correlation_id,
            "user_id": user_id,
            "profile_count": len(profiles)
        }))
        
        return func.HttpResponse(
            json.dumps({
                "user_id": user_id,
                "profiles": profiles,
                "count": len(profiles)
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(json.dumps({
            "event": "get_calendar_profiles_error",
            "correlation_id": correlation_id,
            "user_id": user_id,
            "error": str(e)
        }))
        
        return func.HttpResponse(
            json.dumps({"error": "Internal server error", "message": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
