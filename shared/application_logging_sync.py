"""
Application Logging Utility for Cosmos DB - Synchronous Version

Provides synchronous logging using threading for Service Bus and async triggers.
"""

import httpx
import logging
import threading
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

def get_logging_endpoint() -> Optional[str]:
    """Get application logging endpoint from Key Vault"""
    try:
        from shared.utils import get_secret
        endpoint = get_secret("APPLICATION-LOGGING-ENDPOINT")
        return endpoint
    except Exception as e:
        logger.error(f"[RECALL] Failed to retrieve APPLICATION-LOGGING-ENDPOINT from Key Vault: {e}")
        return None


def log_to_cosmos_sync(
    user_id: str,
    client_id: str,
    severity: str,
    message: str,
    correlation_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> bool:
    """
    Write a single log entry to Cosmos DB via application logging endpoint (synchronous)
    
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
    if not endpoint_url:
        return False
    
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
        response = httpx.post(endpoint_url, json=log_entry, timeout=5.0)
        response.raise_for_status()
        return True
    except Exception as e:
        logger.error(f"[RECALL] Failed to write application log: {e}")
        return False


def log_to_cosmos_background(
    user_id: str,
    client_id: str,
    severity: str,
    message: str,
    correlation_id: Optional[str] = None,
    **metadata
):
    """
    Write log entry in background thread (non-blocking)
    
    Args:
        user_id: User identifier
        client_id: Client/organization identifier
        severity: Log level (INFO, WARNING, ERROR, CRITICAL)
        message: Log message text
        correlation_id: Optional correlation ID for tracing
        **metadata: Metadata as keyword arguments
    """
    def _log():
        try:
            log_to_cosmos_sync(
                user_id=user_id,
                client_id=client_id,
                severity=severity,
                message=message,
                correlation_id=correlation_id,
                metadata=metadata if metadata else None
            )
        except Exception:
            pass  # Fail silently
    
    thread = threading.Thread(target=_log, daemon=True)
    thread.start()


def log_info_sync(
    user_id: str,
    client_id: str,
    message: str,
    correlation_id: Optional[str] = None,
    **metadata
):
    """Log INFO level message in background thread (non-blocking)"""
    log_to_cosmos_background(
        user_id=user_id,
        client_id=client_id,
        severity="INFO",
        message=message,
        correlation_id=correlation_id,
        **metadata
    )


def log_warning_sync(
    user_id: str,
    client_id: str,
    message: str,
    correlation_id: Optional[str] = None,
    **metadata
):
    """Log WARNING level message in background thread (non-blocking)"""
    log_to_cosmos_background(
        user_id=user_id,
        client_id=client_id,
        severity="WARNING",
        message=message,
        correlation_id=correlation_id,
        **metadata
    )


def log_error_sync(
    user_id: str,
    client_id: str,
    message: str,
    correlation_id: Optional[str] = None,
    error: Optional[Exception] = None,
    **metadata
):
    """Log ERROR level message in background thread (non-blocking)"""
    if error:
        metadata["error_type"] = type(error).__name__
        metadata["error_details"] = str(error)
    
    log_to_cosmos_background(
        user_id=user_id,
        client_id=client_id,
        severity="ERROR",
        message=message,
        correlation_id=correlation_id,
        **metadata
    )


def log_critical_sync(
    user_id: str,
    client_id: str,
    message: str,
    correlation_id: Optional[str] = None,
    error: Optional[Exception] = None,
    **metadata
):
    """Log CRITICAL level message in background thread (non-blocking)"""
    if error:
        metadata["error_type"] = type(error).__name__
        metadata["error_details"] = str(error)
    
    log_to_cosmos_background(
        user_id=user_id,
        client_id=client_id,
        severity="CRITICAL",
        message=message,
        correlation_id=correlation_id,
        **metadata
    )
