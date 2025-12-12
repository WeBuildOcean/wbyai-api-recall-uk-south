"""
Application Logging Utility for Cosmos DB

Provides async logging to application-logs container via dedicated logging endpoint.
"""

import httpx
import logging
from typing import Optional, Dict, Any, List, Union
from datetime import datetime

logger = logging.getLogger(__name__)

# Cache the logging endpoint URL
_logging_endpoint: Optional[str] = None


def get_logging_endpoint() -> str:
    """Get application logging endpoint from Key Vault"""
    global _logging_endpoint
    if _logging_endpoint is None:
        from shared.utils import get_secret
        _logging_endpoint = get_secret("APPLICATION-LOGGING-ENDPOINT")
    return _logging_endpoint


async def log_to_cosmos(
    user_id: str,
    client_id: str,
    severity: str,
    message: str,
    correlation_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> bool:
    """
    Write a single log entry to Cosmos DB via application logging endpoint
    
    Args:
        user_id: User identifier
        client_id: Client/organization identifier
        severity: Log level (INFO, WARNING, ERROR, CRITICAL)
        message: Log message text
        correlation_id: Optional correlation ID for tracing
        metadata: Optional metadata dictionary
    
    Returns:
        True if successful, False otherwise
    """
    endpoint_url = get_logging_endpoint()
    
    log_entry = {
        "user_id": user_id,
        "client_id": client_id,
        "severity": severity,
        "message": message
    }
    
    if correlation_id:
        log_entry["correlation_id"] = correlation_id
    
    if metadata:
        log_entry["metadata"] = metadata
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(endpoint_url, json=log_entry)
            response.raise_for_status()
            return True
    except Exception as e:
        logger.error(f"[RECALL] Failed to write application log: {e}")
        return False


async def log_batch_to_cosmos(
    logs: List[Dict[str, Any]]
) -> bool:
    """
    Write multiple log entries to Cosmos DB via application logging endpoint
    
    Args:
        logs: List of log entry dictionaries, each with required fields:
              - user_id
              - client_id
              - severity
              - message
              Optional fields: correlation_id, metadata
    
    Returns:
        True if successful, False otherwise
    """
    endpoint_url = get_logging_endpoint()
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(endpoint_url, json=logs)
            response.raise_for_status()
            return True
    except Exception as e:
        logger.error(f"[RECALL] Failed to write batch application logs: {e}")
        return False


async def log_info(
    user_id: str,
    client_id: str,
    message: str,
    correlation_id: Optional[str] = None,
    **metadata
) -> bool:
    """Log INFO level message"""
    return await log_to_cosmos(
        user_id=user_id,
        client_id=client_id,
        severity="INFO",
        message=message,
        correlation_id=correlation_id,
        metadata=metadata if metadata else None
    )


async def log_warning(
    user_id: str,
    client_id: str,
    message: str,
    correlation_id: Optional[str] = None,
    **metadata
) -> bool:
    """Log WARNING level message"""
    return await log_to_cosmos(
        user_id=user_id,
        client_id=client_id,
        severity="WARNING",
        message=message,
        correlation_id=correlation_id,
        metadata=metadata if metadata else None
    )


async def log_error(
    user_id: str,
    client_id: str,
    message: str,
    correlation_id: Optional[str] = None,
    error: Optional[Exception] = None,
    **metadata
) -> bool:
    """Log ERROR level message with optional exception details"""
    if error:
        if not metadata:
            metadata = {}
        metadata["error_type"] = type(error).__name__
        metadata["error_details"] = str(error)
    
    return await log_to_cosmos(
        user_id=user_id,
        client_id=client_id,
        severity="ERROR",
        message=message,
        correlation_id=correlation_id,
        metadata=metadata if metadata else None
    )


async def log_critical(
    user_id: str,
    client_id: str,
    message: str,
    correlation_id: Optional[str] = None,
    error: Optional[Exception] = None,
    **metadata
) -> bool:
    """Log CRITICAL level message with optional exception details"""
    if error:
        if not metadata:
            metadata = {}
        metadata["error_type"] = type(error).__name__
        metadata["error_details"] = str(error)
    
    return await log_to_cosmos(
        user_id=user_id,
        client_id=client_id,
        severity="CRITICAL",
        message=message,
        correlation_id=correlation_id,
        metadata=metadata if metadata else None
    )
