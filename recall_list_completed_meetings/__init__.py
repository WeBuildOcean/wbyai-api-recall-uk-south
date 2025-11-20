"""
HTTP Trigger: List Completed Meetings

GET /api/completed_meetings?user_id={email}&client_id={client_id}

Returns only meetings with status = "completed"
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_list_completed_meetings function triggered')
    
    user_id = req.params.get('user_id')
    client_id = req.params.get('client_id')
    
    if not user_id or not client_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id and client_id query parameters are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        container = get_cosmos_container("recall-meetings")
        
        # Query for completed meetings only
        query = f"""
        SELECT * FROM c 
        WHERE c.user_id = '{user_id}' 
        AND c.client_id = '{client_id}'
        AND c.status = 'completed'
        ORDER BY c.scheduled_start DESC
        """
        
        meetings = list(container.query_items(
            query,
            enable_cross_partition_query=True
        ))
        
        logger.info(f"Found {len(meetings)} completed meetings for user {user_id}")
        
        return func.HttpResponse(
            json.dumps({"meetings": meetings}),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to retrieve completed meetings: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
