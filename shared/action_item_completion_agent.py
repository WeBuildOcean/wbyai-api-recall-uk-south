"""
Action Item Completion Detection Agent
Uses OpenAI Agents SDK to analyze email communications and determine
which meeting action items have been completed.

Security:
- Only receives email snippets (subject + preview), never full body
- Only outputs structured assessments - no raw email data is persisted
"""

import logging
import os
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from pydantic import BaseModel

from agents import Agent, Runner, RunConfig

logger = logging.getLogger(__name__)


class ActionItemCompletionAssessment(BaseModel):
    action_item_task: str
    action_item_assignee: str
    from_meeting_id: str
    status: str  # completed, in_progress, open
    confidence: float  # 0.0-1.0
    evidence_summary: str
    evidence_email_subject: Optional[str] = None
    evidence_date: Optional[str] = None


class CompletionDetectionResult(BaseModel):
    assessments: list[ActionItemCompletionAssessment]
    scan_timestamp: str


completion_detection_agent = Agent(
    name="Action Item Completion Detector",
    instructions="""You analyze email communications to determine which meeting action items
have been completed, are in progress, or remain open.

RULES:
1. Match email evidence to specific action items based on content relevance.
2. Be CONSERVATIVE - only mark "completed" when confidence is >0.8.
3. Mark "in_progress" for partial evidence (confidence 0.4-0.8).
4. Mark "open" when no relevant email evidence exists (confidence 0.0-0.3).
5. Never fabricate evidence - only reference actual email snippets provided.
6. The evidence_summary should be a brief, human-readable explanation.
7. If an email subject or preview mentions the action item topic, that's evidence.
8. Consider email dates relative to the meeting date - activity after the meeting
   is more relevant than before.

OUTPUT FORMAT:
Return a CompletionDetectionResult with one assessment per action item.
Every action item from the input MUST appear in the output assessments.""",
    model="gpt-5-mini-2025-08-07",
    output_type=CompletionDetectionResult,
)


def _build_detection_prompt(
    action_items: List[Dict[str, Any]],
    email_snippets: List[Dict[str, Any]],
    meeting_context: Optional[str] = None
) -> str:
    """
    Build the prompt for the completion detection agent.

    Args:
        action_items: List of action item dicts with task, assignee, from_meeting_id, etc.
        email_snippets: List of email snippet dicts with subject, preview, from, date
        meeting_context: Optional context about the meeting

    Returns:
        Formatted prompt string
    """
    prompt_parts = []

    if meeting_context:
        prompt_parts.append(f"MEETING CONTEXT:\n{meeting_context}\n")

    prompt_parts.append("ACTION ITEMS TO EVALUATE:")
    for i, item in enumerate(action_items, 1):
        prompt_parts.append(
            f"  {i}. Task: \"{item.get('task', '')}\"\n"
            f"     Assignee: {item.get('assignee', 'Unassigned')}\n"
            f"     Meeting ID: {item.get('from_meeting_id', 'unknown')}\n"
            f"     Meeting Date: {item.get('from_meeting_date', 'unknown')}\n"
            f"     Due Date: {item.get('due_date', 'none')}"
        )

    prompt_parts.append("\nEMAIL EVIDENCE (subject + preview only):")
    if email_snippets:
        for i, email in enumerate(email_snippets, 1):
            prompt_parts.append(
                f"  {i}. Subject: \"{email.get('subject', '')}\"\n"
                f"     From: {email.get('from_name', '')} <{email.get('from_email', '')}>\n"
                f"     Date: {email.get('received_at', '')}\n"
                f"     Preview: \"{email.get('preview', '')[:200]}\""
            )
    else:
        prompt_parts.append("  No relevant emails found.")

    prompt_parts.append(
        "\nAnalyze each action item against the email evidence. "
        "Return an assessment for EVERY action item listed above."
    )

    return "\n".join(prompt_parts)


async def run_completion_detection(
    action_items: List[Dict[str, Any]],
    email_snippets: List[Dict[str, Any]],
    meeting_context: Optional[str] = None
) -> CompletionDetectionResult:
    """
    Run the completion detection agent on action items and email evidence.

    Args:
        action_items: List of action items to evaluate
        email_snippets: List of email snippets as evidence
        meeting_context: Optional meeting context string

    Returns:
        CompletionDetectionResult with assessments for each action item
    """
    if not action_items:
        return CompletionDetectionResult(
            assessments=[],
            scan_timestamp=datetime.now(timezone.utc).isoformat()
        )

    # Ensure OpenAI API key is available
    if not os.environ.get("OPENAI_API_KEY"):
        from shared.utils import get_openai_api_key
        get_openai_api_key()

    prompt = _build_detection_prompt(action_items, email_snippets, meeting_context)

    try:
        result = await Runner.run(
            starting_agent=completion_detection_agent,
            input=prompt,
            run_config=RunConfig(
                workflow_name="action_item_completion_detection",
                trace_id=f"completion_scan_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
            )
        )

        detection_result = result.final_output_as(CompletionDetectionResult)
        logger.info(
            f"[COMPLETION-AGENT] Evaluated {len(action_items)} action items, "
            f"found {sum(1 for a in detection_result.assessments if a.status == 'completed')} completed"
        )
        return detection_result

    except Exception as e:
        logger.error(f"[COMPLETION-AGENT] Detection failed: {e}", exc_info=True)
        # Return all items as "open" on failure - safe fallback
        fallback_assessments = [
            ActionItemCompletionAssessment(
                action_item_task=item.get("task", ""),
                action_item_assignee=item.get("assignee", "Unassigned"),
                from_meeting_id=item.get("from_meeting_id", ""),
                status="open",
                confidence=0.0,
                evidence_summary="Completion detection unavailable"
            )
            for item in action_items
        ]
        return CompletionDetectionResult(
            assessments=fallback_assessments,
            scan_timestamp=datetime.now(timezone.utc).isoformat()
        )
