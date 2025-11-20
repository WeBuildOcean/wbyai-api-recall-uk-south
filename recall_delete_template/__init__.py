"""
HTTP Trigger: Delete AI Extraction Template

DELETE /api/templates/{template_id}?user_id=user@example.com&client_id=OrgID
"""

import azure.functions as func
import json
import logging

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_delete_template function triggered')
    
    template_id = req.route_params.get('template_id')
    user_id = req.params.get('user_id')
    client_id = req.params.get('client_id')
    
    if not user_id or not client_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id and client_id query parameters are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container, log_structured
        
        container = get_cosmos_container("recall-templates")
        
        # Verify template belongs to user before deleting
        try:
            template = container.read_item(item=template_id, partition_key=user_id)
        except:
            return func.HttpResponse(
                json.dumps({"error": "Template not found or access denied"}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Delete template
        container.delete_item(item=template_id, partition_key=user_id)
        
        log_structured(
            correlation_id=user_id,
            event_type="template_deleted",
            data={
                "template_id": template_id,
                "template_name": template.get("template_name"),
                "client_id": client_id
            }
        )
        
        logger.info(f"Template deleted: {template_id} for user {user_id}")
        
        return func.HttpResponse(
            json.dumps({
                "message": "Template deleted successfully",
                "template_id": template_id
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to delete template: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
