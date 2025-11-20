"""
HTTP Trigger: List AI Extraction Templates

GET /api/templates?user_id=user@example.com&client_id=OrgID
"""

import azure.functions as func
import json
import logging

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_list_templates function triggered')
    
    user_id = req.params.get('user_id')
    client_id = req.params.get('client_id')
    
    if not user_id or not client_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id and client_id query parameters are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container
        
        container = get_cosmos_container("recall-templates")
        
        # Query templates for this user (partition key query)
        query = f"SELECT * FROM c WHERE c.user_id = '{user_id}' ORDER BY c.created_at DESC"
        templates = list(container.query_items(query=query, partition_key=user_id))
        
        logger.info(f"Retrieved {len(templates)} templates for user {user_id}")
        
        return func.HttpResponse(
            json.dumps({
                "templates": templates,
                "count": len(templates)
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to list templates: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
