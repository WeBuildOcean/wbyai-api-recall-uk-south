""" 
AI extraction service using OpenAI Agents SDK
Modeled after working Agent Builder code pattern
"""

import logging
import json
import os
from typing import Dict, Any, List
from pydantic import BaseModel
from agents import Agent, ModelSettings, Runner, RunConfig, trace
from openai.types.shared.reasoning import Reasoning
from shared.models import AITemplate
from shared.agent_builder_workflow import run_workflow, WorkflowInput
from azure.servicebus import ServiceBusClient, ServiceBusMessage

logger = logging.getLogger(__name__)

# Set OpenAI API key from environment (handles both hyphenated and underscore formats)
if not os.environ.get("OPENAI_API_KEY"):
    # Check for hyphenated version and set underscore version
    openai_key = os.environ.get("OPENAI-API-KEY")
    if openai_key:
        os.environ["OPENAI_API_KEY"] = openai_key
        logger.info("[AI-EXTRACTION] Set OPENAI_API_KEY from OPENAI-API-KEY environment variable")
    else:
        logger.warning("[AI-EXTRACTION] No OpenAI API key found in environment")


class AIExtractionService:
    """Service for extracting structured insights from transcripts using OpenAI Agents SDK"""
    
    def __init__(self):
        """Initialize AI extraction service"""
        # Check for Service Bus connection (try both naming conventions)
        self.service_bus_connection_string = os.environ.get("ServiceBusConnection") or os.environ.get("SERVICE_BUS_CONN")
        if not self.service_bus_connection_string:
            logger.warning("[AI-EXTRACTION] ServiceBusConnection not configured - tokenisation will be skipped")
        else:
            logger.info("[AI-EXTRACTION] Service Bus configured for tokenisation")
    
    async def extract_insights_from_preprocessed(
        self,
        semantic_input: Dict[str, Any],
        template: AITemplate
    ) -> Dict[str, Any]:
        """
        Extract structured insights from preprocessed transcript using OpenAI Agents SDK
        
        Args:
            semantic_input: Preprocessed semantic schema with transcript and participants
            template: AI extraction template with prompt and configuration
        
        Returns:
            Extracted insights as dict
        """
        try:
            # Format preprocessed transcript to readable text
            transcript_text = self._format_preprocessed_transcript(semantic_input)
            
            # Create agent with template configuration
            # Using None for output_type since template structure is dynamic
            
            # Only use reasoning settings for o1 models
            model_settings_kwargs = {"store": True}
            if template.model.startswith("o1"):
                model_settings_kwargs["reasoning"] = Reasoning(
                    effort="medium",
                    summary="auto"
                )
            
            agent = Agent(
                name=template.template_name,
                instructions=template.prompt,
                model=template.model,
                output_type=None,  # Generic output for flexible template structure
                model_settings=ModelSettings(**model_settings_kwargs)
            )
            
            # Run agent with trace (matching Agent Builder pattern exactly)
            with trace(f"extraction_{template.template_name}"):
                result_temp = await Runner.run(
                    agent,
                    input=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "input_text",
                                    "text": f"Transcript:\n\n{transcript_text}"
                                }
                            ]
                        }
                    ],
                    run_config=RunConfig(
                        trace_metadata={
                            "__trace_source__": "ai-extraction",
                            "template_name": template.template_name
                        }
                    )
                )
            
            # Extract output (matching Agent Builder pattern)
            if not result_temp.final_output:
                raise ValueError("Agent returned no output")
            
            # Parse output based on template format
            if template.output_format == "json":
                # Try to get JSON output
                if hasattr(result_temp.final_output, 'json'):
                    output_text = result_temp.final_output.json()
                elif hasattr(result_temp.final_output, 'model_dump'):
                    parsed_result = result_temp.final_output.model_dump()
                    logger.info(f"[AI-EXTRACTION] Completed for template: {template.template_name}")
                    return parsed_result
                else:
                    output_text = str(result_temp.final_output)
                
                # Parse JSON string
                try:
                    parsed_result = json.loads(output_text)
                except json.JSONDecodeError:
                    # Try to extract JSON from markdown code blocks
                    if "```json" in output_text:
                        json_str = output_text.split("```json")[1].split("```")[0].strip()
                        parsed_result = json.loads(json_str)
                    elif "```" in output_text:
                        json_str = output_text.split("```")[1].split("```")[0].strip()
                        parsed_result = json.loads(json_str)
                    else:
                        logger.warning(f"[AI-EXTRACTION] Could not parse JSON, returning raw output")
                        parsed_result = {"raw_output": output_text}
            else:
                # Plain text output
                if hasattr(result_temp.final_output, 'model_dump'):
                    parsed_result = result_temp.final_output.model_dump()
                else:
                    output_text = str(result_temp.final_output)
                    parsed_result = {"output": output_text}
            
            logger.info(f"[AI-EXTRACTION] Completed for template: {template.template_name}")
            return parsed_result
            
        except Exception as e:
            logger.error(f"[AI-EXTRACTION] Failed for template {template.template_name}: {e}", exc_info=True)
            return {"error": str(e)}
    
    def _format_preprocessed_transcript(self, semantic_input: Dict[str, Any]) -> str:
        """
        Convert preprocessed semantic schema to readable text
        
        Args:
            semantic_input: Preprocessed semantic schema
        
        Returns:
            Formatted transcript text
        """
        lines = []
        transcript = semantic_input.get("transcript", [])
        participants = semantic_input.get("participants", [])
        
        # Add participant information
        if participants:
            lines.append("PARTICIPANTS:")
            for p in participants:
                name = p.get("name", "Unknown")
                role = p.get("role", "Participant")
                email = p.get("email", "")
                if email:
                    lines.append(f"- {name} ({role}) <{email}>")
                else:
                    lines.append(f"- {name} ({role})")
            lines.append("")  # Blank line
        
        # Add transcript
        lines.append("TRANSCRIPT:")
        for turn in transcript:
            speaker = turn.get("speaker", "Unknown")
            text = turn.get("text", "")
            timestamp_start = turn.get("timestamp_start", "")
            
            if text.strip():
                # Include timestamp if available
                if timestamp_start:
                    lines.append(f"[{timestamp_start}] {speaker}: {text}")
                else:
                    lines.append(f"{speaker}: {text}")
        
        return "\n".join(lines)
    
    def send_tokenisation_messages(self, messages: List[Dict[str, Any]]):
        """
        Send tokenisation messages to Service Bus queue
        
        Args:
            messages: List of tokenisation messages to send
        """
        if not self.service_bus_connection_string:
            logger.warning("[AI-EXTRACTION] ServiceBus not configured, skipping tokenisation messages")
            return
        
        if not messages:
            logger.info("[AI-EXTRACTION] No tokenisation messages to send")
            return
        
        try:
            with ServiceBusClient.from_connection_string(self.service_bus_connection_string) as client:
                with client.get_queue_sender(queue_name="tokenisation") as sender:
                    batch_messages = []
                    for msg in messages:
                        service_bus_msg = ServiceBusMessage(
                            body=json.dumps(msg),
                            content_type="application/json"
                        )
                        batch_messages.append(service_bus_msg)
                    
                    # Send all messages in batch
                    sender.send_messages(batch_messages)
                    logger.info(f"[AI-EXTRACTION] Sent {len(messages)} tokenisation messages to Service Bus")
                    
        except Exception as e:
            logger.error(f"[AI-EXTRACTION] Failed to send tokenisation messages: {e}", exc_info=True)
    
    async def extract_from_meeting(
        self,
        user_id: str,
        client_id: str,
        meeting_id: str,
        semantic_input: Dict[str, Any],
        participants: List[Dict[str, str]],
        anonymisation: bool,
        emailsummarisation: bool
    ) -> Dict[str, Any]:
        """
        Run the full meeting extraction workflow using OpenAI Agents SDK
        
        Args:
            user_id: User ID
            client_id: Client ID
            meeting_id: Meeting ID
            semantic_input: Preprocessed semantic schema with transcript
            participants: List of meeting participants
            anonymisation: Whether to anonymize PII
            emailsummarisation: Whether to generate email summary
        
        Returns:
            Complete extraction result matching Agent Builder output structure.
            IMPORTANT: tokenisation_messages are included in the result but NOT sent.
            The caller is responsible for sending tokenisation messages for each user.
        """
        logger.info(f"[AI-EXTRACTION] Running meeting extraction for user {user_id}")
        
        # Create workflow input
        workflow_input = WorkflowInput(
            input_as_text=json.dumps(semantic_input),
            user_id=user_id,
            client_id=client_id,
            meeting_id=meeting_id,
            anonymisation=anonymisation,
            emailsummarisation=emailsummarisation,
            semantic_input=json.dumps(semantic_input),
            participants=json.dumps(participants)
        )
        
        # Run the Agent Builder workflow
        result = await run_workflow(workflow_input)
        
        # CRITICAL: Do NOT send tokenisation messages here!
        # The caller (recall_process_ai_extraction) is responsible for sending
        # tokenisation messages for EACH user in joint meeting scenarios.
        # If we send here, only the primary user gets billed.
        
        tokenisation_count = len(result.get("tokenisation_messages", []))
        logger.info(f"[AI-EXTRACTION] Completed meeting extraction for user {user_id}, {tokenisation_count} tokenisation messages prepared")
        
        return result
