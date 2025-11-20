"""
HTTP Trigger: Get AI Extraction

GET /api/recall/extraction/{meeting_id}
Returns the AI extraction document from recall-extractions container
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_get_extraction function triggered')
    
    meeting_id = req.route_params.get('meeting_id')
    
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Retrieve AI extraction from Cosmos DB
        extractions_container = get_cosmos_container("recall-extractions")
        
        try:
            extraction_doc = extractions_container.read_item(
                item=f"extraction_{meeting_id}",
                partition_key=meeting_id
            )
        except Exception:
            return func.HttpResponse(
                json.dumps({"error": "Extraction not found"}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Return raw document as-is
        return func.HttpResponse(
            json.dumps(extraction_doc),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to retrieve extraction: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
