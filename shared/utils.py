"""
Shared utilities for Recall.ai Integration Function App
"""

import os
import logging
import json
from typing import Optional, Dict, Any
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient
from azure.cosmos import CosmosClient
import httpx
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Singleton instances
_key_vault_client: Optional[SecretClient] = None
_cosmos_client: Optional[CosmosClient] = None
_recall_api_key: Optional[str] = None
_openai_api_key: Optional[str] = None


def get_key_vault_client() -> SecretClient:
    """Get or create Key Vault client using Managed Identity"""
    global _key_vault_client
    if _key_vault_client is None:
        vault_url = os.environ.get("KEY_VAULT_URL", "https://webuildyourai.vault.azure.net/")
        credential = DefaultAzureCredential()
        _key_vault_client = SecretClient(vault_url=vault_url, credential=credential)
        logger.info(f"Key Vault client initialized: {vault_url}")
    return _key_vault_client


def get_secret(secret_name: str) -> str:
    """Retrieve secret from Key Vault"""
    try:
        client = get_key_vault_client()
        secret = client.get_secret(secret_name)
        return secret.value
    except Exception as e:
        logger.error(f"Failed to retrieve secret {secret_name}: {e}")
        raise


def get_recall_api_key() -> str:
    """Get Recall.ai API key from Key Vault"""
    global _recall_api_key
    if _recall_api_key is None:
        _recall_api_key = get_secret("RECALL-API-KEY")
    return _recall_api_key


def get_openai_api_key() -> str:
    """Get OpenAI API key from environment or Key Vault and set as environment variable"""
    global _openai_api_key
    if _openai_api_key is None:
        # First check if already in environment (for local dev)
        _openai_api_key = os.environ.get("OPENAI_API_KEY")
        if _openai_api_key:
            logger.info("OpenAI API key loaded from environment variable")
        else:
            # Retrieve from Key Vault
            _openai_api_key = get_secret("OPENAI-API-KEY")
            os.environ["OPENAI_API_KEY"] = _openai_api_key
            logger.info("OpenAI API key retrieved from Key Vault and set in environment")
    return _openai_api_key


def get_cosmos_client() -> CosmosClient:
    """Get or create Cosmos DB client"""
    global _cosmos_client
    if _cosmos_client is None:
        conn_string = get_secret("COSMOS-CONN")
        _cosmos_client = CosmosClient.from_connection_string(conn_string)
        logger.info("Cosmos DB client initialized")
    return _cosmos_client


def get_cosmos_container(container_name: str):
    """Get Cosmos DB container"""
    client = get_cosmos_client()
    database_name = os.environ.get("COSMOS_DATABASE", "recall-agent")
    database = client.get_database_client(database_name)
    return database.get_container_client(container_name)


async def recall_api_request(
    method: str,
    endpoint: str,
    json_data: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Make authenticated request to Recall.ai API
    
    Args:
        method: HTTP method (GET, POST, PATCH, DELETE)
        endpoint: API endpoint path (e.g., '/api/v1/bot')
        json_data: Optional JSON body
        params: Optional query parameters
    
    Returns:
        JSON response as dict
    """
    api_key = get_recall_api_key()
    base_url = "https://us-west-2.recall.ai"
    url = f"{base_url}{endpoint}"
    
    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json"
    }
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.request(
                method=method,
                url=url,
                json=json_data,
                params=params,
                headers=headers
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"Recall API error: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"Recall API request failed: {e}")
            raise


async def fetch_meeting_metadata(bot_id: str) -> Optional[str]:
    """
    Fetch meeting title from Recall.ai meeting metadata
    
    Args:
        bot_id: Bot ID from Recall.ai
    
    Returns:
        Meeting title string or None if not available
    """
    try:
        # First get bot details to find meeting_metadata ID
        bot_details = await recall_api_request("GET", f"/api/v1/bot/{bot_id}")
        
        # Look for meeting_metadata in recordings
        recordings = bot_details.get("recordings", [])
        if not recordings:
            return None
        
        # Check for meeting_metadata in first recording
        recording = recordings[0]
        meeting_metadata_shortcut = recording.get("media_shortcuts", {}).get("meeting_metadata")
        
        if not meeting_metadata_shortcut:
            return None
        
        # Get the meeting_metadata ID
        meeting_metadata_id = meeting_metadata_shortcut.get("id")
        if not meeting_metadata_id:
            return None
        
        # Fetch the actual metadata
        metadata_response = await recall_api_request("GET", f"/api/v1/meeting_metadata/{meeting_metadata_id}/")
        
        # Extract title from the data
        metadata_data = metadata_response.get("data", {})
        title = metadata_data.get("title")
        
        return title
        
    except Exception as e:
        logger.warning(f"Failed to fetch meeting metadata for bot {bot_id}: {e}")
        return None


def log_structured(correlation_id: str, event_type: str, data: Dict[str, Any]):
    """
    Log structured JSON for observability
    
    Args:
        correlation_id: Unique identifier for tracing
        event_type: Type of event (e.g., 'bot_created', 'transcript_fetched')
        data: Additional event data
    """
    log_entry = {
        "correlation_id": correlation_id,
        "event_type": event_type,
        "timestamp": None,  # Will be added by logging system
        **data
    }
    logger.info(json.dumps(log_entry))


async def store_log_entry(correlation_id: str, event_type: str, data: Dict[str, Any]):
    """
    Store log entry in Cosmos DB recall-logs container
    
    Args:
        correlation_id: Partition key
        event_type: Type of event
        data: Event data
    """
    try:
        container = get_cosmos_container("recall-logs")
        
        log_doc = {
            "id": f"{correlation_id}_{event_type}_{datetime.utcnow().isoformat()}",
            "correlation_id": correlation_id,
            "event_type": event_type,
            "timestamp": datetime.utcnow().isoformat(),
            **data
        }
        
        container.upsert_item(log_doc)
    except Exception as e:
        logger.error(f"Failed to store log entry: {e}")


async def check_user_credits(user_id: str) -> tuple[bool, float, str]:
    """
    Check if user has available credits to proceed with operation.
    Sets insufficient_credits_flag=true when balance <= 0.
    
    Args:
        user_id: User identifier (Azure B2C GUID)
    
    Returns:
        Tuple of (has_credits: bool, balance_usd: float, message: str)
    """
    try:
        # Get cosmos client for shared database
        client = get_cosmos_client()
        database = client.get_database_client("shared")
        tokens_container = database.get_container_client("tokens")
        
        # Try to read user's balance
        try:
            user_tokens = tokens_container.read_item(item=user_id, partition_key=user_id)
            balance_usd = float(user_tokens.get("balance_usd", 0))
            
            if balance_usd <= 0:
                # Set flag for frontend notification
                user_tokens["insufficient_credits_flag"] = True
                user_tokens["insufficient_credits_at"] = datetime.utcnow().isoformat()
                tokens_container.upsert_item(user_tokens)
                
                logger.warning(f"[CREDITS] Insufficient credits flag set for user {user_id}: ${balance_usd:.2f}")
                return False, balance_usd, f"Insufficient credits. Current balance: ${balance_usd:.2f} USD"
            
            # Clear flag if balance is positive and flag was previously set
            if user_tokens.get("insufficient_credits_flag"):
                user_tokens["insufficient_credits_flag"] = False
                user_tokens["insufficient_credits_at"] = None
                tokens_container.upsert_item(user_tokens)
                logger.info(f"[CREDITS] Insufficient credits flag cleared for user {user_id}")
            
            return True, balance_usd, f"Credits available: ${balance_usd:.2f} USD"
            
        except Exception as e:
            # User doesn't have a token balance record
            logger.warning(f"No balance record found for user {user_id}: {e}")
            return False, 0.0, "No credits available. Please add credits to your account."
            
    except Exception as e:
        logger.error(f"Failed to check user credits: {e}")
        # Fail safe - deny access if we can't check
        return False, 0.0, f"Unable to verify credits: {str(e)}"


async def schedule_bot_with_dedup_handling(
    calendar_event_id: str,
    meeting_url: str,
    user_id: str,
    bot_config_payload: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Schedule a bot for a calendar event, handling the case where a bot already exists.
    
    When multiple users are in the same meeting, the first user to schedule creates the bot.
    Subsequent users will get a "bot already exists" error from Recall.ai due to the
    deduplication_key (meeting_url). This function handles that gracefully by:
    1. Trying to schedule the bot
    2. If it fails with "already exists", find the existing bot_id
    3. Return the bot_id either way
    
    Args:
        calendar_event_id: Recall's calendar event ID
        meeting_url: Meeting URL (used for finding existing bot)
        user_id: User ID for fallback query
        bot_config_payload: Bot configuration payload for Recall API
    
    Returns:
        Dict with:
        - bot_id: The bot ID (new or existing)
        - bot_start_time: Scheduled start time (may be None for existing bots)
        - was_existing: True if bot already existed, False if newly created
    """
    try:
        # Try to schedule the bot
        response = await recall_api_request(
            method="POST",
            endpoint=f"/api/v2/calendar-events/{calendar_event_id}/bot/",
            json_data=bot_config_payload
        )
        
        # Success - new bot created
        bot_data = response.get("bot", {})
        bot_id = bot_data.get("id")
        bot_start_time = response.get("start_time")
        
        logger.info(f"[BOT-SCHEDULE] New bot created: {bot_id} for event {calendar_event_id}")
        
        return {
            "bot_id": bot_id,
            "bot_start_time": bot_start_time,
            "was_existing": False
        }
        
    except Exception as e:
        error_str = str(e).lower()
        
        # Check if this is a "bot already exists" error
        # Recall.ai typically returns 400 or 409 with message about duplicate/existing bot
        is_duplicate_error = any(keyword in error_str for keyword in [
            "already",
            "duplicate",
            "exists",
            "deduplication"
        ])
        
        if not is_duplicate_error:
            # This is a real error, re-raise it
            logger.error(f"[BOT-SCHEDULE] Failed to schedule bot: {e}")
            raise
        
        # Bot already exists - find it from another user's meeting record
        logger.info(f"[BOT-SCHEDULE] Bot already exists for meeting_url, finding existing bot_id")
        
        try:
            meetings_container = get_cosmos_container("recall-meetings")
            
            # Query for any meeting with same meeting_url that has a bot_id
            query = f"""
            SELECT c.bot_id FROM c 
            WHERE c.meeting_url = '{meeting_url}'
            AND c.bot_id != null
            AND c.bot_scheduled = true
            """
            
            existing_meetings = list(meetings_container.query_items(
                query,
                enable_cross_partition_query=True
            ))
            
            if existing_meetings and existing_meetings[0].get("bot_id"):
                existing_bot_id = existing_meetings[0]["bot_id"]
                logger.info(f"[BOT-SCHEDULE] Found existing bot_id: {existing_bot_id} for meeting_url")
                
                return {
                    "bot_id": existing_bot_id,
                    "bot_start_time": None,  # Unknown for existing bot
                    "was_existing": True
                }
            
            # Couldn't find existing bot - this shouldn't happen but handle it
            logger.error(f"[BOT-SCHEDULE] Duplicate error but couldn't find existing bot for meeting_url: {meeting_url}")
            raise Exception(f"Bot scheduling failed and couldn't find existing bot: {e}")
            
        except Exception as lookup_error:
            if "Bot scheduling failed" in str(lookup_error):
                raise
            logger.error(f"[BOT-SCHEDULE] Failed to lookup existing bot: {lookup_error}")
            raise Exception(f"Bot scheduling failed: {e}")
