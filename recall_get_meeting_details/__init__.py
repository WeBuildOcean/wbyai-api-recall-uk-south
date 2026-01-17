"""
HTTP Trigger: Get Meeting Details with Transcript

GET /api/recall/meetings/{meeting_id}?user_id=f01496a0-...&client_id=default

Returns meeting details, transcript, and AI extraction results

CRITICAL: meeting_id format is "{user_id}_{calendar_event_id}" to support multiple users
in the same meeting. The transcript is stored with shared_transcript_id (transcript_{bot_id})
so multiple users can access the same transcript.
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
        # CRITICAL: Transcripts are stored with shared_transcript_id (transcript_{bot_id})
        # Multiple users share the same transcript via this ID
        transcript = None
        transcripts_container = get_cosmos_container("recall-transcripts")
        shared_transcript_id = meeting.get("shared_transcript_id")
        
        if shared_transcript_id:
            try:
                # Transcripts use bot_id-based ID for sharing, partition key is primary meeting_id
                # Query by ID to find it regardless of partition
                query = f"SELECT * FROM c WHERE c.id = '{shared_transcript_id}'"
                transcripts = list(transcripts_container.query_items(
                    query,
                    enable_cross_partition_query=True
                ))
                if transcripts:
                    transcript = transcripts[0]
            except Exception as e:
                logger.warning(f"Failed to fetch transcript {shared_transcript_id}: {e}")
        else:
            logger.info(f"No shared_transcript_id found for meeting {meeting_id}")
        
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
