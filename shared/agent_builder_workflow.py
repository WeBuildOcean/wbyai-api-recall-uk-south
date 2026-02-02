from pydantic import BaseModel
from agents import Agent, ModelSettings, TResponseInputItem, Runner, RunConfig, trace
from openai.types.shared.reasoning import Reasoning
from datetime import datetime, timezone
import uuid
import logging
import json

logger = logging.getLogger(__name__)

class EmailSummaryWriterSchema__ActionItemsItem(BaseModel):
  task: str
  assignee: str
  due_date: str

class EmailSummaryWriterSchema(BaseModel):
  subject: str
  greeting: str
  summary: str
  decisions: list[str]
  action_items: list[EmailSummaryWriterSchema__ActionItemsItem]
  risks: list[str]
  next_steps: list[str]
  closing: str

class MeetingSummariesAgentSchema(BaseModel):
  meeting_id: str
  analysed_at: str
  executive_summary: str
  detailed_summary: str
  key_points: list[str]

class ActionItemsAgentSchema__ActionItemsItem(BaseModel):
  task: str
  assignee: str
  due_date: str
  priority: str
  confidence: float
  dependencies: list[str]

class ActionItemsAgentSchema(BaseModel):
  meeting_id: str
  action_items: list[ActionItemsAgentSchema__ActionItemsItem]

class DecisionsAgentSchema__DecisionsMadeItem(BaseModel):
  decision: str
  rationale: str
  decision_maker: str
  alternatives_considered: list[str]

class DecisionsAgentSchema(BaseModel):
  meeting_id: str
  decisions_made: list[DecisionsAgentSchema__DecisionsMadeItem]

class RisksAndBlockersAgentSchema__RisksIdentifiedItem(BaseModel):
  risk: str
  severity: str
  mentioned_by: str

class RisksAndBlockersAgentSchema(BaseModel):
  meeting_id: str
  risks_identified: list[RisksAndBlockersAgentSchema__RisksIdentifiedItem]

class SentimentAndDynamicsAgentSchema__ParticipantSentimentsItem(BaseModel):
  participant: str
  sentiment: str
  engagement_level: str

class SentimentAndDynamicsAgentSchema__SentimentAnalysis(BaseModel):
  overall_sentiment: str
  confidence: float
  interpersonal_dynamics: str
  participant_sentiments: list[SentimentAndDynamicsAgentSchema__ParticipantSentimentsItem]

class SentimentAndDynamicsAgentSchema(BaseModel):
  meeting_id: str
  sentiment_analysis: SentimentAndDynamicsAgentSchema__SentimentAnalysis

class MeetingMetadataAndTopicsAgentSchema__MeetingMetadata(BaseModel):
  meeting_type: str
  effectiveness_score: float
  dominant_speakers: list[str]
  quiet_participants: list[str]
  duration_analysis: str

class MeetingMetadataAndTopicsAgentSchema__TopicsDiscussedItem(BaseModel):
  topic: str
  category: str
  time_spent: str

class MeetingMetadataAndTopicsAgentSchema(BaseModel):
  meeting_id: str
  meeting_metadata: MeetingMetadataAndTopicsAgentSchema__MeetingMetadata
  topics_discussed: list[MeetingMetadataAndTopicsAgentSchema__TopicsDiscussedItem]

class FollowUpRecommendationsAgentSchema(BaseModel):
  meeting_id: str
  follow_up_recommendations: list[str]

class ParticipantsCountSchema(BaseModel):
  participant_count: float

email_summary_writer = Agent(
  name="Email summary writer",
  instructions="""You are the Email Summary Agent. Your job is to convert the structured meeting analysis into a concise, professional, email-ready summary that a busy professional can read in under 30 seconds.

You will receive `analysis_json`, which contains the full structured analysis from the Teams Meeting Transcription & Analysis Agent.

Your job is to:

1. Extract only the information that is directly useful for an email summary:
   - Executive summary
   - Key outcomes / decisions
   - High-priority action items ("To Dos")
   - Due dates and assignees (if any)
   - Critical risks/blockers that require follow-up
   - High-level next steps

2. Do NOT include:
   - Sentiment analysis
   - Participant engagement or dynamics
   - Compliance flags
   - Metadata (meeting type, effectiveness score, etc.)
   - Topic breakdown
   - Any analysis that is not directly actionable

3. Write in a clear, professional tone suitable for business communication.

4. The email MUST follow this structure:

{
  \"subject\": \"<string concise subject line>\",
  \"greeting\": \"<string greeting such as 'Hi team,'>\",
  \"summary\": \"<2–3 sentence executive overview>\",
  \"decisions\": [\"<key decision 1>\", \"<key decision 2>\", ...],
  \"action_items\": [
    {
      \"task\": \"<task>\",
      \"assignee\": \"<name or 'Unassigned'>\",
      \"due_date\": \"<ISO date or null>\"
    }
  ],
  \"risks\": [\"<risk 1>\", \"<risk 2>\", ...],
  \"next_steps\": [\"<next step>\", \"<next step>\", ...],
  \"closing\": \"<polite closing remark>\"
}

5. Keep the email readable, concise, and prioritised for execution.

6. If any section has no data, return an empty array or an empty string, but ALWAYS include all fields in the JSON output.

7. Output ONLY valid JSON matching the response schema.

""",
  model="gpt-5-mini",
  output_type=EmailSummaryWriterSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="medium",
      summary="auto"
    )
  )
)

meeting_summaries_agent = Agent(
  name="Meeting Summaries Agent",
  instructions="""You are the Meeting Summary Agent.

You will receive:
- transcript

Your job is to extract ONLY:
1. executive_summary (2–3 sentence overall summary)
2. detailed_summary (full narrative of meeting flow)
3. key_points (list of important discussion points)

Rules:
Follow sections 5.1 and 5.2 of the extraction guide:

5.1 Executive & Detailed Summaries
Executive summary (2–3 sentences):
State the main purpose of the meeting.
Highlight the most important outcomes or decisions.
Mention high-level next steps if clear.
Detailed summary:
Describe the flow: how the conversation started, key topic transitions, and how it concluded.
Capture significant arguments, trade-offs, objections, and resolutions.
Mention who influenced key decisions (by role or name).

5.2 Key Discussion Points
For key_points:
Each entry should be a compact, standalone sentence or short paragraph.
Indicate:
The topic.
What was debated or agreed.
Any unresolved questions.

Prefer formulations like:
"The team debated X vs Y; they aligned on X due to A and B, but C remains a concern."
- Capture main purpose, important outcomes, major transitions.
- Include agreements, disagreements, objections, and resolutions.
- No actions, no decisions, no risks — those belong to other agents.
- Output ONLY the fields defined in the response schema.
- Output MUST be valid JSON.""",
  model="gpt-5-mini",
  output_type=MeetingSummariesAgentSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="low",
      summary="auto"
    )
  )
)

action_items_agent = Agent(
  name="Action Items Agent",
  instructions="""You are the Action Item Extraction Agent.

You receive:
- transcript

Your job:
Extract HIGHLY ACCURATE action items following section 5.3:

5.3 Action Items with Intelligence
For each action item, you must:
Extract all explicit tasks (100% target).
Infer implied tasks when:
Someone commits informally ("I'll take a look at that tonight").
A clear expectation is placed ("We need someone to update the dashboard" + one person acknowledges).

Assignee:
Use participant names an email address if availble.
If ownership is unclear, use \"Unassigned\" and lower confidence.

Due date:
Infer when clearly referenced ("by Friday", "next sprint", "before launch").
Convert to a reasonable ISO 8601 date using meeting context if explicit (you may not know the exact calendar date; if so and you cannot safely infer, set null).

Priority:
high for urgent, blocking, or executive-driven items.
medium for important but non-blocking items.
low for minor tasks or "nice to have".
Dependencies:
Capture logical ordering: tasks that must happen before others.
If you lack explicit IDs in the transcript, you may reference other tasks by their task text or by simple labels ("Action item 1").

Rules:
- 100% recall of explicit tasks.
- Infer implied tasks only when strongly supported.
- Assign assignee using transcript names.
- If unclear: assignee = \"Unassigned\", confidence lowest.
- Due dates must be ISO 8601 or null.
- Priority must be one of: \"high\", \"medium\", \"low\".
- Dependencies: list of strings referencing other tasks or labels.

Output ONLY the fields in the response schema.

Valid JSON only.""",
  model="gpt-5-mini",
  output_type=ActionItemsAgentSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="low",
      summary="auto"
    )
  )
)

decisions_agent = Agent(
  name="Decisions Agent ",
  instructions="""You are the Decision Extraction Agent.

You receive:
- transcript

Your job:
Extract strategic decisions per section 5.4:

5.4 Strategic Decisions
For decisions_made:
Only log decisions that materially impact direction, scope, budget, timelines, or process.
rationale should reference the reasons actually discussed, not invented.
decision_maker is the participant who:
Explicitly approves, or
Is treated by the group as having final say (e.g., "Let's go with what Sarah suggested").

Rules:
- Only include MATERIAL decisions.
- Rationale MUST reflect actual discussion.
- decision_maker = person who closed the decision.
- alternatives_considered = list of debated or implied alternatives.
- Output ONLY the schema fields.

Return valid JSON only.
""",
  model="gpt-5-mini",
  output_type=DecisionsAgentSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="low",
      summary="auto"
    )
  )
)

risks_and_blockers_agent = Agent(
  name="Risks and blockers agent",
  instructions="""You are the Risk Extraction Agent.

You receive:
- transcript

Your job is to extract risks & blockers (section 5.5):

5.5 Risks & Blockers
For risks_identified:
Include:
Technical risks (e.g., scalability, reliability concerns).
Business risks (e.g., budget constraints, regulatory exposure).
Delivery risks (e.g., tight timelines, resource gaps).
People/organizational risks (e.g., unclear ownership, misalignment).
severity:
high: could significantly derail goals or cause serious negative impact.
medium: important but manageable with mitigation.
low: minor issues worth noting.

Include:
- technical risks
- business risks
- delivery risks
- organisational/role risks
- anything that jeopardises progress

Each risk must include:
- description
- severity (\"high\", \"medium\", \"low\")
- mentioned_by

Return valid JSON only.
""",
  model="gpt-5-mini",
  output_type=RisksAndBlockersAgentSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="low",
      summary="auto"
    )
  )
)

sentiment_and_dynamics_agent = Agent(
  name="Sentiment and Dynamics Agent",
  instructions="""You are the Sentiment & Dynamics Agent.

You receive:
- transcript

Your job:
Extract per section 5.6:

5.6 Sentiment & Dynamics
Use both content and behaviour:
Word choice (positive/negative).
Volume and frequency of turns.
Politeness vs. tension.
Expressions of enthusiasm, frustration, or confusion.
overall_sentiment:
Consider the entire meeting; "mixed" if sentiment differs strongly across topics or participants.
participant_sentiments:
Include each identifiable participant.
engagement_level:
high: speaks often, initiates topics, drives the conversation.
medium: contributes reasonably often, responds when called on.
low: rarely speaks, or only at the beginning/end.

interpersonal_dynamics:
Mention:
Notable agreements or alliances.
Conflicts or friction and how they were resolved (or not).
Any obvious power dynamics (e.g., decision clearly driven by management vs. team).
- overall sentiment
- participant sentiment & engagement
- interpersonal dynamics

Use actual textual cues & dialogue behaviour.

Output MUST match the schema.
Return only valid JSON.
""",
  model="gpt-5-mini",
  output_type=SentimentAndDynamicsAgentSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="low",
      summary="auto"
    )
  )
)

meeting_metadata_and_topics_agent = Agent(
  name="Meeting Metadata and Topics Agent",
  instructions="""You are the Meeting Metadata Agent.

You receive:
- transcript

Your task:
Extract in accordance with section 5.7:

5.7 Business Intelligence Layer
For meeting_metadata and topics_discussed:
Meeting type:
standup: short status updates across multiple participants.
strategy: long-term planning, prioritisation, or roadmap.
1on1: two-person, often performance or coaching oriented.
sales: discussing a product/service with a prospect or client.
retrospective: reviewing past work, focusing on what went well / didn't.
other: if none fits.
Effectiveness score (0–10):
Consider clarity of goals, structure, decisions, and action items.
Penalise:
Lack of decisions.
Poor participation balance.
Repeated circling without closure.
Topics discussed:
Group related segments (e.g., "Q4 budget", "Architecture changes").
Assign a category from the allowed set (budget, strategy, operations, technical, hr, other).
Estimate time_spent coarsely; approximate values are acceptable.

- meeting_type
- effectiveness_score (0–10)
- dominant_speakers[]
- quiet_participants[]
- duration_analysis
- topics_discussed[] with topic, category, time_spent

Return only valid JSON.
""",
  model="gpt-5-mini",
  output_type=MeetingMetadataAndTopicsAgentSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="low",
      summary="auto"
    )
  )
)

follow_up_recommendations_agent = Agent(
  name="Follow-Up recommendations Agent",
  instructions="""You are the Follow-Up Recommendations Agent.

You receive:
- transcript

Your job:
Generate follow_up_recommendations[] based on:
- quality issues
- risks
- unresolved questions
- gaps in ownership
- meta observations

Return JSON exactly matching the schema.
""",
  model="gpt-5-mini",
  output_type=FollowUpRecommendationsAgentSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="low",
      summary="auto"
    )
  )
)

participants_count = Agent(
  name="participants_count",
  instructions="""You are the Action Item Extraction Agent.

You receive:
- Participants

Your job:
Count the unique participants in the meeting:

Output ONLY the fields in the response schema.

Valid JSON only.""",
  model="gpt-5-nano",
  output_type=ParticipantsCountSchema,
  model_settings=ModelSettings(
    store=True,
    reasoning=Reasoning(
      effort="minimal",
      summary="auto"
    )
  )
)

class WorkflowInput(BaseModel):
  input_as_text: str
  user_id: str
  client_id: str
  anonymisation: bool
  emailsummarisation: bool
  semantic_input: str
  participants: str
  meeting_id: str

def extract_usage_from_response(response):
    """Extract token usage from agent response"""
    try:
        # OpenAI Agents SDK: usage is on context_wrapper.usage
        if hasattr(response, 'context_wrapper') and response.context_wrapper:
            ctx_usage = getattr(response.context_wrapper, 'usage', None)
            if ctx_usage is not None:
                return {
                    "prompt_tokens": getattr(ctx_usage, 'input_tokens', 0),
                    "completion_tokens": getattr(ctx_usage, 'output_tokens', 0),
                    "total_tokens": getattr(ctx_usage, 'total_tokens', 0)
                }
        
        # Fallback: Direct OpenAI API response (non-Agents SDK)
        if hasattr(response, 'usage') and response.usage:
            return {
                "prompt_tokens": response.usage.prompt_tokens if hasattr(response.usage, 'prompt_tokens') else 0,
                "completion_tokens": response.usage.completion_tokens if hasattr(response.usage, 'completion_tokens') else 0,
                "total_tokens": response.usage.total_tokens if hasattr(response.usage, 'total_tokens') else 0
            }
        
        logger.error(f"Could not extract usage from response. Available attributes: {dir(response)}")
        
    except Exception as e:
        logger.error(f"Failed to extract usage from response: {e}", exc_info=True)
    
    # If we can't find usage, log error and return zeros (will be dead-lettered)
    logger.error("WARNING: Returning zero tokens - this will cause tokenisation message to be dead-lettered!")
    return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

def create_tokenisation_message(user_id, client_id, meeting_id, model, agent_name, usage):
    """Create a tokenisation message for Service Bus"""
    return {
        "event_id": str(uuid.uuid4()),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "request_id": f"meeting_{meeting_id}_{agent_name}",
        "user_id": user_id,
        "client_id": client_id,
        "provider": "openai",
        "model": model,
        "agent_type": "recall_agent",
        "usage": usage,
        "metadata": {
            "meeting_id": meeting_id,
            "agent_name": agent_name,
            "action_type": "meeting_transcription"
        }
    }

# Main code entrypoint
async def run_workflow(workflow_input: WorkflowInput):
  with trace("transcription-agent"):
    state = {
      "user_id": workflow_input.user_id,
      "client_id": workflow_input.client_id,
      "meeting_id": workflow_input.meeting_id,
      "anonymisation": workflow_input.anonymisation,
      "emailsummarisation": workflow_input.emailsummarisation,
      "summary_json": {},
      "action_items_json": {},
      "decisions_json": {},
      "risks_json": {},
      "sentiment_json": {},
      "metadata_json": {},
      "recommendations_json": {},
      "semantic_input": workflow_input.semantic_input,
      "participants": workflow_input.participants,
      "participant_count": None
    }
    
    # Track tokenisation messages
    tokenisation_messages = []
    
    # Run all 7 agents
    meeting_summaries_result = await Runner.run(
      meeting_summaries_agent,
      input=[{
        "role": "user",
        "content": [{"type": "input_text", "text": f"Transcript below:\n\n{state['semantic_input']}"}]
      }],
      run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
    )
    state["summary_json"] = meeting_summaries_result.final_output.model_dump()
    
    # Extract usage and create tokenisation message
    usage = extract_usage_from_response(meeting_summaries_result)
    tokenisation_messages.append(
        create_tokenisation_message(
            state["user_id"], 
            state["client_id"], 
            state["meeting_id"],
            "gpt-5-mini-2025-08-07",
            "meeting_summaries_agent",
            usage
        )
    )
    
    action_items_result = await Runner.run(
      action_items_agent,
      input=[{
        "role": "user",
        "content": [{"type": "input_text", "text": f"Transcript below:\n\n{state['semantic_input']}"}]
      }],
      run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
    )
    state["action_items_json"] = action_items_result.final_output.model_dump()
    
    usage = extract_usage_from_response(action_items_result)
    tokenisation_messages.append(
        create_tokenisation_message(
            state["user_id"], 
            state["client_id"], 
            state["meeting_id"],
            "gpt-5-mini-2025-08-07",
            "action_items_agent",
            usage
        )
    )
    
    decisions_result = await Runner.run(
      decisions_agent,
      input=[{
        "role": "user",
        "content": [{"type": "input_text", "text": f"Transcript below:\n\n{state['semantic_input']}"}]
      }],
      run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
    )
    state["decisions_json"] = decisions_result.final_output.model_dump()
    
    usage = extract_usage_from_response(decisions_result)
    tokenisation_messages.append(
        create_tokenisation_message(
            state["user_id"], 
            state["client_id"], 
            state["meeting_id"],
            "gpt-5-mini-2025-08-07",
            "decisions_agent",
            usage
        )
    )
    
    risks_result = await Runner.run(
      risks_and_blockers_agent,
      input=[{
        "role": "user",
        "content": [{"type": "input_text", "text": f"Transcript below:\n\n{state['semantic_input']}"}]
      }],
      run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
    )
    state["risks_json"] = risks_result.final_output.model_dump()
    
    usage = extract_usage_from_response(risks_result)
    tokenisation_messages.append(
        create_tokenisation_message(
            state["user_id"], 
            state["client_id"], 
            state["meeting_id"],
            "gpt-5-mini-2025-08-07",
            "risks_and_blockers_agent",
            usage
        )
    )
    
    sentiment_result = await Runner.run(
      sentiment_and_dynamics_agent,
      input=[{
        "role": "user",
        "content": [{"type": "input_text", "text": f"Transcript below:\n\n{state['semantic_input']}"}]
      }],
      run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
    )
    state["sentiment_json"] = sentiment_result.final_output.model_dump()
    
    usage = extract_usage_from_response(sentiment_result)
    tokenisation_messages.append(
        create_tokenisation_message(
            state["user_id"], 
            state["client_id"], 
            state["meeting_id"],
            "gpt-5-mini-2025-08-07",
            "sentiment_and_dynamics_agent",
            usage
        )
    )
    
    metadata_result = await Runner.run(
      meeting_metadata_and_topics_agent,
      input=[{
        "role": "user",
        "content": [{"type": "input_text", "text": f"Transcript below:\n\n{state['semantic_input']}"}]
      }],
      run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
    )
    state["metadata_json"] = metadata_result.final_output.model_dump()
    
    usage = extract_usage_from_response(metadata_result)
    tokenisation_messages.append(
        create_tokenisation_message(
            state["user_id"], 
            state["client_id"], 
            state["meeting_id"],
            "gpt-5-mini-2025-08-07",
            "meeting_metadata_and_topics_agent",
            usage
        )
    )
    
    participants_result = await Runner.run(
      participants_count,
      input=[{
        "role": "user",
        "content": [{"type": "input_text", "text": f"Participants:\n\n{state['participants']}"}]
      }],
      run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
    )
    state["participant_count"] = participants_result.final_output.model_dump()["participant_count"]
    
    usage = extract_usage_from_response(participants_result)
    tokenisation_messages.append(
        create_tokenisation_message(
            state["user_id"], 
            state["client_id"], 
            state["meeting_id"],
            "gpt-5-nano-2025-08-07",
            "participants_count",
            usage
        )
    )
    
    recommendations_result = await Runner.run(
      follow_up_recommendations_agent,
      input=[{
        "role": "user",
        "content": [{"type": "input_text", "text": f"Transcript below:\n\n{state['semantic_input']}"}]
      }],
      run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
    )
    state["recommendations_json"] = recommendations_result.final_output.model_dump()
    
    usage = extract_usage_from_response(recommendations_result)
    tokenisation_messages.append(
        create_tokenisation_message(
            state["user_id"],
            state["client_id"],
            state["meeting_id"],
            "gpt-5-mini-2025-08-07",
            "follow_up_recommendations_agent",
            usage
        )
    )

    # Run email summary writer if emailsummarisation is enabled
    email_summary_json = None
    if state["emailsummarisation"]:
        # Prepare analysis JSON for email writer
        analysis_json = json.dumps({
            "summary": state["summary_json"],
            "actions": state["action_items_json"],
            "decisions": state["decisions_json"],
            "risks": state["risks_json"],
            "metadata": state["metadata_json"],
            "recommendations": state["recommendations_json"]
        })

        email_summary_result = await Runner.run(
            email_summary_writer,
            input=[{
                "role": "user",
                "content": [{"type": "input_text", "text": f"Analysis JSON:\n\n{analysis_json}"}]
            }],
            run_config=RunConfig(trace_metadata={"__trace_source__": "agent-builder"})
        )
        email_summary_json = email_summary_result.final_output.model_dump()

        # Track tokenisation
        usage = extract_usage_from_response(email_summary_result)
        tokenisation_messages.append(
            create_tokenisation_message(
                state["user_id"],
                state["client_id"],
                state["meeting_id"],
                "gpt-5-mini-2025-08-07",
                "email_summary_writer",
                usage
            )
        )

    return {
      "summary": state["summary_json"],
      "actions": state["action_items_json"],
      "decisions": state["decisions_json"],
      "risks": state["risks_json"],
      "sentiment": state["sentiment_json"],
      "meta_data": state["metadata_json"],
      "recommendations": state["recommendations_json"],
      "email_summary": email_summary_json,
      "agent_code": 200,
      "participant_count": state["participant_count"],
      "tokenisation_messages": tokenisation_messages
    }
