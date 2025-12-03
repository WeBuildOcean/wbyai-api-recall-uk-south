"""
HTTP Trigger: OPTIONS Handler for CORS Preflight Requests

Handles all CORS preflight requests for the recall/* API routes.

CRITICAL: This handler uses service-specific route prefix "recall/{*path}"
to avoid APIM routing conflicts. Never use catch-all "{*path}" pattern.
"""

import azure.functions as func
import logging

logger = logging.getLogger(__name__)


async def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    Handle OPTIONS preflight requests for CORS.
    
    Returns 204 No Content with appropriate CORS headers.
    """
    logger.info(f'[RECALL] OPTIONS request for path: {req.route_params.get("path", "/")}')
    
    # CORS headers for production, staging, and local development
    cors_headers = {
        "Access-Control-Allow-Origin": "*",  # Adjust in production to specific domains
        "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization, x-correlation-id, x-functions-key",
        "Access-Control-Max-Age": "86400",  # 24 hours
        "Access-Control-Allow-Credentials": "true"
    }
    
    return func.HttpResponse(
        status_code=204,
        headers=cors_headers
    )
