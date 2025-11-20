"""
HTTP Trigger: Apply AI Template to Existing Transcript

POST /api/recall/transcript/{meeting_id}/apply-template
Body:
{
    "template_id": "template_uuid_123",
    "user_id": "user@example.com"
}
"""

import azure.functions as func
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_apply_template function triggered')
    
    meeting_id = req.route_params.get('meeting_id')
    
    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON body"}),
            status_code=400,
            mimetype="application/json"
        )
    
    template_id = req_body.get("template_id")
    user_id = req_body.get("user_id")
    
    if not template_id or not user_id:
        return func.HttpResponse(
            json.dumps({"error": "template_id and user_id are required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container, log_structured
        from shared.ai_extraction import AIExtractionService
        from shared.models import AITemplate
        from azure.cosmos.exceptions import CosmosResourceNotFoundError
        
        # Get template
        templates_container = get_cosmos_container("recall-templates")
        try:
            template_doc = templates_container.read_item(
                item=template_id,
                partition_key=user_id
            )
            template = AITemplate(**template_doc)
        except CosmosResourceNotFoundError:
            return func.HttpResponse(
                json.dumps({
                    "error": "Template not found",
                    "error_code": "TEMPLATE_NOT_FOUND"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # Get transcript
        transcripts_container = get_cosmos_container("recall-transcripts")
        try:
            transcript_record = transcripts_container.read_item(
                item=f"transcript_{meeting_id}",
                partition_key=meeting_id
            )
        except CosmosResourceNotFoundError:
            return func.HttpResponse(
                json.dumps({
                    "error": "Transcript not found or not ready",
                    "error_code": "TRANSCRIPT_NOT_FOUND"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # Extract transcript data
        transcript_data = transcript_record.get("transcript_data", [])
        
        if not transcript_data:
            return func.HttpResponse(
                json.dumps({
                    "error": "Transcript data is empty",
                    "error_code": "TRANSCRIPT_EMPTY"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        # Apply AI extraction with custom template
        ai_service = AIExtractionService()
        ai_extraction = await ai_service.extract_insights(transcript_data, template)
        
        # Store AI extraction in recall-extractions container
        extractions_container = get_cosmos_container("recall-extractions")
        extraction_doc = {
            "id": f"extraction_{meeting_id}",
            "meeting_id": meeting_id,
            "bot_id": transcript_record.get("bot_id"),
            "user_id": user_id,
            "client_id": transcript_record.get("client_id", "default"),
            "extraction_results": ai_extraction,
            "template_id": template_id,
            "template_name": template.template_name,
            "created_at": datetime.utcnow().isoformat()
        }
        extractions_container.upsert_item(extraction_doc)
        
        log_structured(
            correlation_id=meeting_id,
            event_type="template_applied",
            data={
                "meeting_id": meeting_id,
                "template_id": template_id,
                "user_id": user_id
            }
        )
        
        logger.info(f"Template {template_id} applied to meeting {meeting_id}")
        
        return func.HttpResponse(
            json.dumps({
                "message": "Template applied successfully",
                "meeting_id": meeting_id,
                "ai_extraction": ai_extraction
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to apply template: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
