"""
HTTP Trigger: Get Meeting Details with Transcript

GET /api/meetings/{meeting_id}?user_id=user@example.com&client_id=default

Returns meeting details, transcript, and AI extraction results
"""

import azure.functions as func
import json
import logging

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_get_meeting_details function triggered')
    
    meeting_id = req.route_params.get('meeting_id')
    user_id = req.params.get('user_id')
    client_id = req.params.get('client_id', 'default')
    
    if not user_id:
        return func.HttpResponse(
            json.dumps({"error": "user_id query parameter is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        from shared.utils import get_cosmos_container
        
        # Get meeting record
        meetings_container = get_cosmos_container("recall-meetings")
        try:
            meeting = meetings_container.read_item(item=meeting_id, partition_key=meeting_id)
        except:
            return func.HttpResponse(
                json.dumps({"error": "Meeting not found"}),
                status_code=404,
                mimetype="application/json"
            )
        
        # Verify user owns this meeting
        if meeting.get("user_id") != user_id or meeting.get("client_id") != client_id:
            return func.HttpResponse(
                json.dumps({"error": "Access denied"}),
                status_code=403,
                mimetype="application/json"
            )
        
        # Get transcript if available
        transcript = None
        transcripts_container = get_cosmos_container("recall-transcripts")
        try:
            transcript = transcripts_container.read_item(item=f"transcript_{meeting_id}", partition_key=meeting_id)
        except:
            logger.info(f"No transcript found for meeting {meeting_id}")
        
        response_data = {
            "meeting": meeting,
            "transcript": transcript
        }
        
        logger.info(f"Retrieved meeting details for {meeting_id}")
        
        return func.HttpResponse(
            json.dumps(response_data),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to get meeting details: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
