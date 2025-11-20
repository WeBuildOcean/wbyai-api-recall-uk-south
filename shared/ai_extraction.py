"""
AI extraction service using OpenAI directly (not Azure OpenAI)
"""

import logging
import json
from typing import Dict, Any, List, Optional
from openai import OpenAI
from shared.utils import get_secret
from shared.models import AITemplate

logger = logging.getLogger(__name__)


class AIExtractionService:
    """Service for extracting structured insights from transcripts using AI"""
    
    def __init__(self):
        self.client: Optional[OpenAI] = None
    
    def _initialize_client(self):
        """Initialize OpenAI client (direct, not Azure OpenAI)"""
        if self.client is None:
            api_key = get_secret("OPENAI-API-KEY")
            
            # Use OpenAI directly (not Azure OpenAI)
            from openai import OpenAI
            self.client = OpenAI(api_key=api_key)
            logger.info("OpenAI client initialized")
    
    async def extract_insights(
        self,
        transcript_data: List[Dict[str, Any]],
        template: AITemplate
    ) -> Dict[str, Any]:
        """
        Extract structured insights from transcript using AI template
        
        Args:
            transcript_data: Raw transcript from Recall.ai (list of speaker turns)
            template: AI extraction template with prompt and configuration
        
        Returns:
            Extracted insights as dict
        """
        try:
            self._initialize_client()
            
            # Convert transcript to readable text format
            transcript_text = self._format_transcript(transcript_data)
            
            # Build messages
            messages = [
                {
                    "role": "system",
                    "content": "You are an expert at analyzing meeting transcripts and extracting structured information."
                },
                {
                    "role": "user",
                    "content": f"{template.prompt}\n\nTranscript:\n{transcript_text}"
                }
            ]
            
            # Call Azure OpenAI (no max_tokens specified - will use model default)
            response = self.client.chat.completions.create(
                model=template.model,
                messages=messages,
                temperature=template.temperature
            )
            
            # Extract response content
            content = response.choices[0].message.content
            
            # Parse response
            if template.output_format == "json":
                try:
                    result = json.loads(content)
                except json.JSONDecodeError:
                    # Try to extract JSON from markdown code blocks
                    if "```json" in content:
                        json_str = content.split("```json")[1].split("```")[0].strip()
                        result = json.loads(json_str)
                    elif "```" in content:
                        json_str = content.split("```")[1].split("```")[0].strip()
                        result = json.loads(json_str)
                    else:
                        result = {"raw_output": content}
            else:
                result = {"output": content}
            
            logger.info(f"AI extraction completed for template: {template.template_name}")
            return result
            
        except Exception as e:
            logger.error(f"AI extraction failed: {e}")
            return {"error": str(e)}
    
    def _format_transcript(self, transcript_data: List[Dict[str, Any]]) -> str:
        """
        Convert Recall.ai transcript format to readable text
        
        Args:
            transcript_data: List of speaker turns with words
        
        Returns:
            Formatted transcript text
        """
        lines = []
        for turn in transcript_data:
            speaker = turn.get("speaker", "Unknown")
            words = turn.get("words", [])
            text = " ".join([w.get("text", "") for w in words])
            if text.strip():
                lines.append(f"{speaker}: {text}")
        
        return "\n".join(lines)
    
    async def extract_default_summary(
        self,
        transcript_data: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Extract default summary when no custom template is provided
        
        Args:
            transcript_data: Raw transcript from Recall.ai
        
        Returns:
            Default summary with key points, action items, and sentiment
        """
        default_prompt = """
Analyze this meeting transcript and provide a structured summary in JSON format with the following fields:

1. "summary": A brief 2-3 sentence overview of the meeting
2. "key_points": List of main discussion points (max 5)
3. "action_items": List of action items with assignee if mentioned (format: {"task": "...", "assignee": "...", "due_date": "..."})
4. "decisions_made": List of decisions made during the meeting
5. "sentiment": Overall sentiment (positive, neutral, or negative)
6. "next_steps": Recommended next steps

Return ONLY valid JSON, no additional text.
"""
        
        default_template = AITemplate(
            id="default",
            user_id="system",
            client_id="system",
            template_name="Default Summary",
            prompt=default_prompt,
            model="gpt-5-2025-08-07",
            temperature=1.0,
            output_format="json"
        )
        
        return await self.extract_insights(transcript_data, default_template)
