"""
HTTP Trigger: List User's Meetings

GET /api/recall/meetings?user_id={email}&client_id={client_id}&status={status}
Returns list of meetings for a user, optionally filtered by status
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_list_meetings function triggered')
    
    user_id = req.params.get('user_id')
    client_id = req.params.get('client_id', 'default')
    status_filter = req.params.get('status')  # Optional: scheduled, in_progress, completed, failed, cancelled
    limit = req.params.get('limit', '50')
    
    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id query parameter is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        container = get_cosmos_container("recall-meetings")
        
        # Build query with client_id filter
        if status_filter:
            query = f"SELECT * FROM c WHERE c.user_id = '{user_id}' AND c.client_id = '{client_id}' AND c.status = '{status_filter}' ORDER BY c.created_at DESC"
        else:
            query = f"SELECT * FROM c WHERE c.user_id = '{user_id}' AND c.client_id = '{client_id}' ORDER BY c.created_at DESC"
        
        meetings = list(container.query_items(query, enable_cross_partition_query=True))
        
        # Apply limit if specified
        try:
            limit_int = int(limit)
            meetings = meetings[:limit_int]
        except:
            pass
        
        return func.HttpResponse(
            json.dumps({
                "user_id": user_id,
                "client_id": client_id,
                "count": len(meetings),
                "meetings": meetings
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to list meetings: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
