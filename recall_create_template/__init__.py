"""
HTTP Trigger: Create AI Extraction Template

POST /api/templates
Body:
{
    "user_id": "user@example.com",
    "client_id": "OrgID",
    "template_name": "Sales Call Summary",
    "template_description": "Extract key points from sales calls",
    "prompt": "Extract the following from this meeting transcript:\n1. Key discussion points\n2. Action items\n3. Next steps",
    "output_format": "json"
}
"""

import azure.functions as func
import json
import logging
from datetime import datetime
import uuid

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_create_template function triggered')
    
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
    template_name = req_body.get("template_name")
    prompt = req_body.get("prompt")
    
    if not user_id or not client_id or not template_name or not prompt:
        return func.HttpResponse(
            json.dumps({"error": "user_id, client_id, template_name, and prompt are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container, log_structured
        
        template_id = f"template_{uuid.uuid4()}"
        now = datetime.utcnow().isoformat()
        
        template_doc = {
            "id": template_id,
            "user_id": user_id,
            "client_id": client_id,
            "template_name": template_name,
            "template_description": req_body.get("template_description"),
            "prompt": prompt,
            "model": "gpt-5-2025-08-07",
            "temperature": 1.0,
            "output_format": req_body.get("output_format", "json"),
            "is_active": req_body.get("is_active", True),
            "created_at": now,
            "updated_at": now
        }
        
        container = get_cosmos_container("recall-templates")
        container.upsert_item(template_doc)
        
        log_structured(
            correlation_id=user_id,
            event_type="template_created",
            data={
                "template_id": template_id,
                "template_name": template_name,
                "client_id": client_id
            }
        )
        
        logger.info(f"Template created: {template_id} for user {user_id}")
        
        return func.HttpResponse(
            json.dumps({
                "message": "Template created successfully",
                "template_id": template_id,
                "template": template_doc
            }),
            status_code=201,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to create template: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
