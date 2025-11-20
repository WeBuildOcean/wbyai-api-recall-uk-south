"""
HTTP Trigger: Generate AI Extraction Prompt

POST /api/recall/generate-prompt
Body:
{
    "role_description": "I am a sales team leader that runs a team of 4 people",
    "user_id": "user@example.com" (optional, for logging)
}

Uses OpenAI to transform user's role description into a detailed, tailored 
extraction prompt that maintains the standard structure while focusing on 
role-relevant content.
"""

import azure.functions as func
import json
import logging
from openai import OpenAI
from shared.utils import get_secret

logger = logging.getLogger(__name__)

# Base template that all prompts must follow
BASE_TEMPLATE = """Analyze this meeting transcript and provide a structured summary in JSON format with the following fields:

1. "summary": A brief 2-3 sentence overview of the meeting
2. "key_points": List of main discussion points (max 5)
3. "action_items": List of action items with assignee if mentioned (format: {"task": "...", "assignee": "...", "due_date": "..."})
4. "decisions_made": List of decisions made during the meeting
5. "sentiment": Overall sentiment (positive, neutral, or negative)
6. "next_steps": Recommended next steps

Return ONLY valid JSON, no additional text."""


async def main(req: func.HttpRequest) -> func.HttpResponse:
    logger.info('recall_generate_prompt function triggered')
    
    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "Invalid JSON body"}),
            status_code=400,
            mimetype="application/json"
        )
    
    role_description = req_body.get("role_description")
    user_id = req_body.get("user_id")
    
    if not role_description:
        return func.HttpResponse(
            json.dumps({"error": "role_description is required"}),
            status_code=400,
            mimetype="application/json"
        )
    
    try:
        # Initialize OpenAI client
        api_key = get_secret("OPENAI-API-KEY")
        client = OpenAI(api_key=api_key)
        
        # Build system message for prompt generation
        system_message = """You are an expert at creating AI extraction prompts for meeting transcription analysis.

Your task is to take a user's role description and transform the base template into a tailored prompt that:
1. Maintains the exact same JSON structure and output format
2. Adds role-specific focus and context awareness
3. Still captures ALL important information (not just role-specific content)
4. Provides intelligent emphasis on topics relevant to the user's role
5. Uses professional language appropriate for AI analysis

The output should be a complete, ready-to-use prompt that replaces the base template."""
        
        # Build user message with role description and base template
        user_message = f"""Base template:
{BASE_TEMPLATE}

User's role: {role_description}

Generate a tailored version of this prompt that:
- Keeps the same JSON output structure (summary, key_points, action_items, decisions_made, sentiment, next_steps)
- Adds contextual understanding for this specific role
- Emphasizes topics relevant to their work (e.g., for sales: targets, deals, pipeline, customer feedback)
- Still captures general meeting content (don't ignore non-role-specific information)
- Maintains professional tone

Return ONLY the new prompt text, no explanations or additional text."""
        
        # Call OpenAI to generate tailored prompt
        response = client.chat.completions.create(
            model="gpt-5-nano-2025-08-07",
            messages=[
                {"role": "system", "content": system_message},
                {"role": "user", "content": user_message}
            ],
            temperature=1.0
        )
        
        # Extract generated prompt
        generated_prompt = response.choices[0].message.content.strip()
        
        logger.info(f"Generated tailored prompt for role: {role_description[:50]}...")
        if user_id:
            logger.info(f"User: {user_id}")
        
        return func.HttpResponse(
            json.dumps({
                "prompt": generated_prompt,
                "role_description": role_description,
                "model_used": "gpt-5-nano-2025-08-07"
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logger.error(f"Failed to generate prompt: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
