"""
HTTP Trigger: Update AI Extraction Template

PATCH /api/templates/{template_id}
Body:
{
    "user_id": "user@example.com",
    "client_id": "OrgID",
    "template_name": "Updated Sales Call Summary",
    "template_description": "Updated description",
    "prompt": "Updated prompt...",
    "output_format": "json",
    "is_active": false
}
"""

import azure.functions as func
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_update_template function triggered')
    
    template_id = req.route_params.get('template_id')
    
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
    
    if not user_id or not client_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id and client_id are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container, log_structured
        
        container = get_cosmos_container("recall-templates")
        
        # Get existing template
        try:
            template = container.read_item(item=template_id, partition_key=user_id)
        except:
            return func.HttpResponse(
                json.dumps({"error": "Template not found or access denied"}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Update only user-editable fields (model and temperature are fixed)
        updatable_fields = [
            "template_name", "template_description", "prompt", 
            "output_format", "is_active"
        ]
        
        for field in updatable_fields:
            if field in req_body:
                template[field] = req_body[field]
        
        # Ensure fixed values remain
        template["model"] = "gpt-5-2025-08-07"
        template["temperature"] = 1.0
        template["updated_at"] = datetime.utcnow().isoformat()
        
        # Remove max_tokens if it exists (no longer used)
        if "max_tokens" in template:
            del template["max_tokens"]
        
        # Save updated template
        container.upsert_item(template)
        
        log_structured(
            correlation_id=user_id,
            event_type="template_updated",
            data={
                "template_id": template_id,
                "template_name": template.get("template_name"),
                "client_id": client_id
            }
        )
        
        logger.info(f"Template updated: {template_id} for user {user_id}")
        
        return func.HttpResponse(
            json.dumps({
                "message": "Template updated successfully",
                "template": template
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to update template: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
