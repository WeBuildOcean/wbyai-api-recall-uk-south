"""
HTTP Trigger: Get Single AI Extraction Template

GET /api/templates/{template_id}?user_id=user@example.com&client_id=OrgID
"""

import azure.functions as func
import json
import logging

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_get_template function triggered')
    
    template_id = req.route_params.get('template_id')
    user_id = req.params.get('user_id')
    client_id = req.params.get('client_id')
    
    if not user_id or not client_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id and client_id query parameters are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    if not template_id:
        return func.HttpResponse(
            json.dumps({"error": "template_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container
        from azure.cosmos.exceptions import CosmosResourceNotFoundError
        
        container = get_cosmos_container("recall-templates")
        
        try:
            template = container.read_item(
                item=template_id,
                partition_key=user_id
            )
            
            logger.info(f"Retrieved template: {template_id} for user {user_id}")
            
            return func.HttpResponse(
                json.dumps({"template": template}),
                status_code=200,
                mimetype="application/json"
            )
            
        except CosmosResourceNotFoundError:
            return func.HttpResponse(
                json.dumps({
                    "error": "Template not found",
                    "error_code": "TEMPLATE_NOT_FOUND"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
    except Exception as e:
        logger.error(f"Failed to retrieve template: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
