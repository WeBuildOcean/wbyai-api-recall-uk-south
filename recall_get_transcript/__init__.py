"""
HTTP Trigger: Get Transcript

GET /api/recall/transcript/{meeting_id}
Returns the raw transcript document from recall-transcripts container
"""

import azure.functions as func
import json
import logging
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_get_transcript function triggered')
    
    meeting_id = req.route_params.get('meeting_id')
    
    if not meeting_id:
        return func.HttpResponse(
            json.dumps({"error": "meeting_id is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Retrieve transcript from Cosmos DB
        transcripts_container = get_cosmos_container("recall-transcripts")
        
        try:
            transcript_doc = transcripts_container.read_item(
                item=f"transcript_{meeting_id}",
                partition_key=meeting_id
            )
        except Exception:
            return func.HttpResponse(
                json.dumps({"error": "Transcript not found"}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Return raw document as-is
        return func.HttpResponse(
            json.dumps(transcript_doc),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to retrieve transcript: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
