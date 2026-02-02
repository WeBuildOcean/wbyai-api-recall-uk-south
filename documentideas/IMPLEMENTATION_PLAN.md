# Implementation Plan: Meeting Preparation Agent & Post-Meeting Email Automation

## Executive Summary

This plan outlines the implementation of two major features for the Recall.ai transcription agent:

1. **Meeting Preparation Agent**: Proactive system that sends briefing packs 24 hours before meetings, including historical context, open action items, pending decisions, and AI-generated agendas
2. **Post-Meeting Email Automation**: Automated email summaries sent to all participants after meeting completion, containing executive summary, action items, decisions, and next steps

**Estimated Complexity**: HIGH
**Implementation Time**: 4-5 weeks (with proper testing and documentation)
**Dependencies**: Email service (SendGrid/Resend), existing Agent Builder workflow, Cosmos DB schema extensions

---

## Current State Analysis

### Existing Infrastructure ✅
- **Agent Builder Workflow**: Already has `email_summary_writer` agent (lines 102-163 in `agent_builder_workflow.py`)
- **Email Schema Defined**: `EmailSummaryWriterSchema` with subject, summary, action_items, decisions, risks, next_steps
- **Database Containers**: recall-meetings, recall-transcripts, recall-extractions, recall-settings, recall-users
- **Calendar Integration**: Full calendar sync via Recall.ai (Google Calendar, Outlook)
- **Webhook Flow**: Complete bot lifecycle handling (bot.done triggers AI extraction)
- **Multi-User Support**: Joint meeting handling with shared transcripts
- **Service Bus Queues**: recall-preprocessing, recall-extraction, tokenisation

### Missing Components ❌
- **Email Service Integration**: No SendGrid/Resend implementation
- **Post-Meeting Email Sending**: Email summary writer agent runs but emails not sent
- **Meeting Prep Container**: No database schema for briefing packs
- **Historical Analysis Queries**: No logic to aggregate previous meeting data
- **Timer-Triggered Functions**: No scheduled briefing delivery
- **Questionnaire System**: No pre-meeting questionnaire infrastructure
- **Smart Scheduling Logic**: No calendar optimization analyzer

---

## Requirements Restatement

### Feature 1: Meeting Preparation Agent

**Core Functionality**:
- 24 hours before scheduled meeting, generate and email briefing pack to all participants
- Briefing pack contains:
  - Previous meeting summaries with same participant group
  - Open action items from previous meetings (still unresolved)
  - Pending decisions requiring follow-up
  - Relevant context documents (future enhancement)
  - AI-generated suggested agenda based on historical patterns

**Optional Features**:
- Pre-meeting questionnaire system where participants can submit:
  - Desired meeting outcomes
  - Current blockers
  - Updates on previous action items
  - AI aggregates responses into live brief
- Smart scheduling suggestions based on:
  - Calendar availability
  - Time zone optimization
  - Historical productivity patterns
  - Meeting fatigue detection

### Feature 2: Post-Meeting Email Automation

**Core Functionality**:
- After AI extraction completes (in `recall_process_ai_extraction`), send email to each participant
- Email contains:
  - Brief executive summary (2-3 sentences)
  - Key decisions made
  - Action items assigned to them (personalized)
  - High-priority risks/blockers
  - Next steps
- Use email_summary_writer agent output (already generated)
- Extract participant emails from meeting metadata
- Track email delivery status

---

## Implementation Phases

## Phase 1: Email Service Foundation (Week 1)

### 1.1 Email Provider: Azure Communication Services
**Confirmed**: Using **Azure Communication Services (ACS)**
- Already part of Azure ecosystem
- Native integration with Azure resources
- Minimal cost for email delivery
- Built-in deliverability and compliance
- Email domain: `meetings@webuildyourai.com` or similar

### 1.2 Create Email Service Module
**File**: `shared/email_service.py`

```python
from azure.communication.email import EmailClient

class EmailService:
    def __init__(self):
        # Initialize Azure Communication Services Email client
        connection_string = get_secret("ACS-CONNECTION-STRING")
        self.email_client = EmailClient.from_connection_string(connection_string)
        self.sender_email = get_secret("ACS-EMAIL-SENDER")

    async def send_briefing_pack(
        self,
        recipient_email: str,
        meeting_title: str,
        briefing_content: Dict[str, Any]
    ) -> bool:
        """Send 24-hour advance briefing pack"""
        pass

    async def send_post_meeting_summary(
        self,
        recipient_email: str,
        meeting_title: str,
        summary_content: EmailSummaryWriterSchema
    ) -> bool:
        """Send post-meeting summary to participant"""
        pass

    async def send_questionnaire(
        self,
        recipient_email: str,
        meeting_id: str,
        questionnaire_url: str
    ) -> bool:
        """Send pre-meeting questionnaire link"""
        pass
```

**Key Features**:
- HTML email templates with proper formatting
- Retry logic with exponential backoff
- Delivery tracking
- Error logging to Cosmos (recall-logs)
- Rate limiting protection

### 1.3 Email Templates
Create HTML templates:
- `briefing_pack.html` - 24-hour advance briefing
- `post_meeting_summary.html` - Meeting summary with action items
- `questionnaire_invite.html` - Pre-meeting questionnaire link

### 1.4 Key Vault Configuration
Add secrets:
- `ACS-CONNECTION-STRING` - Azure Communication Services connection string
- `ACS-EMAIL-SENDER` - Configured sender email address (e.g., `meetings@webuildyourai.com`)

---

## Phase 2: Database Schema Extensions (Week 1)

### 2.1 Create Meeting Prep Container
**Container**: `recall-meeting-prep`
**Partition Key**: `meeting_id`

**Document Schema**:
```json
{
  "id": "prep_{meeting_id}",
  "meeting_id": "{user_id}_{calendar_event_id}",
  "user_id": "user@example.com",
  "client_id": "default",
  "scheduled_start": "2025-02-15T10:00:00Z",
  "participants": ["user1@example.com", "user2@example.com"],

  "briefing_pack": {
    "generated_at": "2025-02-14T10:00:00Z",
    "sent_at": "2025-02-14T10:05:00Z",
    "delivery_status": "sent",
    "content": {
      "previous_meetings": [
        {
          "meeting_id": "previous_meeting_1",
          "date": "2025-01-20T14:00:00Z",
          "executive_summary": "Discussed Q1 roadmap...",
          "open_action_items_count": 3
        }
      ],
      "open_action_items": [
        {
          "task": "Update API documentation",
          "assignee": "user1@example.com",
          "from_meeting_id": "previous_meeting_1",
          "due_date": "2025-02-10T00:00:00Z",
          "status": "overdue"
        }
      ],
      "pending_decisions": [
        {
          "decision": "Choose between React and Vue",
          "from_meeting_id": "previous_meeting_1",
          "rationale": "Team debated frameworks..."
        }
      ],
      "suggested_agenda": [
        "Review Q1 roadmap progress",
        "Finalize framework decision",
        "Discuss API documentation status"
      ]
    }
  },

  "questionnaire": {
    "created_at": "2025-02-14T10:00:00Z",
    "sent_at": "2025-02-14T10:05:00Z",
    "responses": [
      {
        "participant_email": "user1@example.com",
        "submitted_at": "2025-02-14T15:30:00Z",
        "desired_outcomes": "Finalize Q1 priorities",
        "blockers": "Waiting on design mockups",
        "action_item_updates": "API docs 80% complete"
      }
    ],
    "aggregated_brief": "Team wants to finalize Q1 priorities..."
  },

  "created_at": "2025-02-14T10:00:00Z",
  "updated_at": "2025-02-14T15:30:00Z"
}
```

### 2.2 Extend User Settings
**Container**: `recall-settings`

Add to settings object:
```json
{
  "meeting_prep": {
    "enabled": true,
    "briefing_timing_hours": 24,
    "questionnaire_enabled": false,
    "email_notifications": true,
    "include_historical_context": true,
    "auto_generate_agenda": true
  },
  "post_meeting_emails": {
    "enabled": true,
    "send_to_all_participants": true,
    "personalize_action_items": true
  }
}
```

### 2.3 Extend Models
**File**: `shared/models.py`

Add new models:
```python
class MeetingPrepRecord(BaseModel):
    id: str
    meeting_id: str
    user_id: str
    client_id: str
    scheduled_start: datetime
    participants: List[str]
    briefing_pack: Optional[Dict[str, Any]]
    questionnaire: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime

class BriefingPackContent(BaseModel):
    previous_meetings: List[Dict[str, Any]]
    open_action_items: List[Dict[str, Any]]
    pending_decisions: List[Dict[str, Any]]
    suggested_agenda: List[str]

class QuestionnaireResponse(BaseModel):
    participant_email: str
    submitted_at: datetime
    desired_outcomes: str
    blockers: str
    action_item_updates: str
```

---

## Phase 3: Post-Meeting Email Automation (Week 2)

### 3.1 Modify AI Extraction Function
**File**: `recall_process_ai_extraction/__init__.py`

**Current Flow**:
1. Fetch preprocessed transcript
2. Run Agent Builder workflow (includes email_summary_writer)
3. Store extraction results
4. Send tokenisation messages
5. ✅ Complete

**New Flow** (add after line 203):
```python
# NEW: Send post-meeting emails if enabled
if extraction_results.get("email_summary"):
    await send_post_meeting_emails(
        meeting_id=primary_meeting_id,
        participants=semantic_input.get("participants", []),
        email_summary=extraction_results["email_summary"],
        user_contexts=user_contexts
    )
```

### 3.2 Implement Email Sending Logic
**File**: `shared/email_helpers.py`

```python
async def send_post_meeting_emails(
    meeting_id: str,
    participants: List[Dict[str, str]],
    email_summary: EmailSummaryWriterSchema,
    user_contexts: List[Dict[str, str]]
):
    """
    Send post-meeting summary emails to all participants

    Args:
        meeting_id: Meeting identifier
        participants: List of participant objects with name, email
        email_summary: Output from email_summary_writer agent
        user_contexts: List of user contexts for this meeting
    """
    email_service = EmailService()

    # Get meeting details
    meetings_container = get_cosmos_container("recall-meetings")
    primary_meeting = meetings_container.read_item(
        item=meeting_id,
        partition_key=meeting_id
    )

    meeting_title = primary_meeting.get("meeting_title", "Your Meeting")

    # Send email to each participant
    for participant in participants:
        participant_email = participant.get("email")

        if not participant_email:
            continue

        # Check user settings for this participant
        try:
            settings = get_cosmos_container("recall-settings").read_item(
                item=participant_email,
                partition_key=participant_email
            )
            if not settings.get("settings", {}).get("post_meeting_emails", {}).get("enabled", True):
                logger.info(f"Post-meeting emails disabled for {participant_email}")
                continue
        except:
            pass  # User has no settings, send by default

        # Personalize action items for this participant
        personalized_summary = personalize_email_summary(
            email_summary,
            participant_email,
            participant.get("name")
        )

        # Send email
        try:
            success = await email_service.send_post_meeting_summary(
                recipient_email=participant_email,
                meeting_title=meeting_title,
                summary_content=personalized_summary
            )

            if success:
                logger.info(f"Post-meeting email sent to {participant_email}")
            else:
                logger.error(f"Failed to send email to {participant_email}")

        except Exception as e:
            logger.error(f"Error sending email to {participant_email}: {e}")

def personalize_email_summary(
    summary: EmailSummaryWriterSchema,
    participant_email: str,
    participant_name: str
) -> EmailSummaryWriterSchema:
    """Filter action items relevant to this participant"""
    personalized = summary.copy()

    # Filter action items assigned to this participant
    personalized.action_items = [
        item for item in summary.action_items
        if item.assignee.lower() in [participant_email.lower(), participant_name.lower()]
        or item.assignee.lower() == "unassigned"
    ]

    # Update greeting
    personalized.greeting = f"Hi {participant_name},"

    return personalized
```

### 3.3 Update Agent Builder Workflow
**File**: `shared/agent_builder_workflow.py`

Modify `run_workflow` function to run email_summary_writer agent (currently commented out or missing):

```python
# After line 767, before return statement:

# Run email summary writer if emailsummarisation enabled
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

# Update return statement to include email_summary
return {
    "summary": state["summary_json"],
    "actions": state["action_items_json"],
    "decisions": state["decisions_json"],
    "risks": state["risks_json"],
    "sentiment": state["sentiment_json"],
    "meta_data": state["metadata_json"],
    "recommendations": state["recommendations_json"],
    "email_summary": email_summary_json,  # NEW
    "agent_code": 200,
    "participant_count": state["participant_count"],
    "tokenisation_messages": tokenisation_messages
}
```

---

## Phase 4: Meeting Preparation Core Logic (Week 2-3)

### 4.1 Historical Meeting Analyzer
**File**: `shared/meeting_prep_service.py`

```python
class MeetingPrepService:
    """Service for generating meeting preparation materials"""

    async def generate_briefing_pack(
        self,
        meeting_id: str,
        user_id: str,
        participants: List[str],
        scheduled_start: datetime
    ) -> BriefingPackContent:
        """
        Generate comprehensive briefing pack for upcoming meeting

        Args:
            meeting_id: Meeting identifier
            user_id: Primary user organizing meeting
            participants: List of participant emails
            scheduled_start: Meeting start time

        Returns:
            BriefingPackContent with historical context and suggestions
        """

        # 1. Find previous meetings with same participant group
        previous_meetings = await self._find_similar_meetings(
            participants,
            exclude_meeting_id=meeting_id,
            limit=5
        )

        # 2. Aggregate open action items from previous meetings
        open_action_items = await self._aggregate_open_action_items(
            previous_meetings
        )

        # 3. Extract pending decisions
        pending_decisions = await self._extract_pending_decisions(
            previous_meetings
        )

        # 4. Generate AI-powered agenda suggestions
        suggested_agenda = await self._generate_suggested_agenda(
            previous_meetings,
            open_action_items,
            pending_decisions
        )

        return BriefingPackContent(
            previous_meetings=previous_meetings,
            open_action_items=open_action_items,
            pending_decisions=pending_decisions,
            suggested_agenda=suggested_agenda
        )

    async def _find_similar_meetings(
        self,
        participants: List[str],
        exclude_meeting_id: str,
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Find previous meetings with similar participant group"""
        meetings_container = get_cosmos_container("recall-meetings")
        extractions_container = get_cosmos_container("recall-extractions")

        # Query for completed meetings with overlapping participants
        # Use cross-partition query to find all meetings
        query = f"""
        SELECT c.meeting_id, c.scheduled_start, c.meeting_title, c.bot_id
        FROM c
        WHERE c.status = 'completed'
        AND c.meeting_id != '{exclude_meeting_id}'
        ORDER BY c.scheduled_start DESC
        """

        all_meetings = list(meetings_container.query_items(
            query,
            enable_cross_partition_query=True
        ))

        # Filter by participant overlap (need to check extractions for participants)
        similar_meetings = []
        for meeting in all_meetings:
            try:
                extraction = extractions_container.read_item(
                    item=f"extraction_{meeting['meeting_id']}",
                    partition_key=meeting['meeting_id']
                )

                # Get participants from extraction
                meeting_participants = extraction.get("extraction_results", {}).get("summary", {}).get("participants", [])

                # Calculate overlap
                overlap = set(participants) & set(meeting_participants)
                if len(overlap) >= 2:  # At least 2 shared participants
                    # Fetch executive summary
                    summary = extraction.get("extraction_results", {}).get("summary", {}).get("executive_summary", "")
                    action_items = extraction.get("extraction_results", {}).get("actions", {}).get("action_items", [])

                    similar_meetings.append({
                        "meeting_id": meeting["meeting_id"],
                        "date": meeting["scheduled_start"],
                        "title": meeting.get("meeting_title", "Untitled Meeting"),
                        "executive_summary": summary,
                        "open_action_items_count": len([a for a in action_items if a.get("status") != "completed"])
                    })
            except:
                continue  # Skip meetings without extraction

            if len(similar_meetings) >= limit:
                break

        return similar_meetings

    async def _aggregate_open_action_items(
        self,
        previous_meetings: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Aggregate unresolved action items from previous meetings"""
        extractions_container = get_cosmos_container("recall-extractions")

        open_items = []
        for meeting in previous_meetings:
            try:
                extraction = extractions_container.read_item(
                    item=f"extraction_{meeting['meeting_id']}",
                    partition_key=meeting['meeting_id']
                )

                action_items = extraction.get("extraction_results", {}).get("actions", {}).get("action_items", [])

                # Filter for open items (not completed)
                for item in action_items:
                    # Check if overdue
                    due_date_str = item.get("due_date")
                    status = "open"
                    if due_date_str:
                        due_date = datetime.fromisoformat(due_date_str.replace("Z", "+00:00"))
                        if due_date < datetime.now(timezone.utc):
                            status = "overdue"

                    open_items.append({
                        "task": item.get("task"),
                        "assignee": item.get("assignee"),
                        "due_date": due_date_str,
                        "priority": item.get("priority"),
                        "from_meeting_id": meeting["meeting_id"],
                        "from_meeting_date": meeting["date"],
                        "status": status
                    })
            except:
                continue

        # Sort by priority and due date
        open_items.sort(key=lambda x: (
            0 if x["priority"] == "high" else 1 if x["priority"] == "medium" else 2,
            x["due_date"] or "9999-12-31"
        ))

        return open_items

    async def _extract_pending_decisions(
        self,
        previous_meetings: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Extract decisions that need follow-up"""
        extractions_container = get_cosmos_container("recall-extractions")

        pending = []
        for meeting in previous_meetings:
            try:
                extraction = extractions_container.read_item(
                    item=f"extraction_{meeting['meeting_id']}",
                    partition_key=meeting['meeting_id']
                )

                decisions = extraction.get("extraction_results", {}).get("decisions", {}).get("decisions_made", [])

                # Extract decisions that mention "follow-up", "revisit", "pending", etc.
                for decision in decisions:
                    rationale = decision.get("rationale", "").lower()
                    if any(keyword in rationale for keyword in ["follow-up", "revisit", "pending", "tbd", "to be determined"]):
                        pending.append({
                            "decision": decision.get("decision"),
                            "rationale": decision.get("rationale"),
                            "decision_maker": decision.get("decision_maker"),
                            "from_meeting_id": meeting["meeting_id"],
                            "from_meeting_date": meeting["date"]
                        })
            except:
                continue

        return pending

    async def _generate_suggested_agenda(
        self,
        previous_meetings: List[Dict[str, Any]],
        open_action_items: List[Dict[str, Any]],
        pending_decisions: List[Dict[str, Any]]
    ) -> List[str]:
        """Use AI to generate suggested agenda based on context"""
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

        # Build context for AI
        context = f"""
Previous meetings context:
{json.dumps(previous_meetings, indent=2)}

Open action items requiring follow-up:
{json.dumps(open_action_items, indent=2)}

Pending decisions:
{json.dumps(pending_decisions, indent=2)}

Based on this context, suggest a logical agenda for the upcoming meeting.
Include:
1. Status updates on open action items
2. Resolution of pending decisions
3. Follow-up on unresolved topics from previous meetings

Return a simple JSON array of agenda items (strings only).
Example: ["Review Q1 roadmap progress", "Finalize framework decision"]
"""

        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a meeting agenda expert. Generate concise, actionable agenda items."},
                {"role": "user", "content": context}
            ],
            temperature=0.7,
            response_format={"type": "json_object"}
        )

        result = json.loads(response.choices[0].message.content)
        return result.get("agenda_items", [])
```

### 4.2 Timer-Triggered Briefing Delivery
**New Function**: `recall_send_briefing_packs/`

Create new Azure Function with **Timer Trigger**:
- Schedule: `0 0 10 * * *` (Daily at 10:00 AM UTC)
- Finds all meetings starting in 24-30 hours
- Generates and sends briefing packs

**File**: `recall_send_briefing_packs/__init__.py`

```python
import azure.functions as func
import logging
from datetime import datetime, timedelta, timezone
from shared.meeting_prep_service import MeetingPrepService
from shared.email_service import EmailService
from shared.utils import get_cosmos_container

logger = logging.getLogger(__name__)

async def main(timer: func.TimerRequest) -> None:
    """
    Timer-triggered function to send briefing packs 24 hours before meetings

    Runs daily at 10:00 AM UTC
    """
    logger.info("recall_send_briefing_packs timer trigger started")

    # Calculate time window: meetings starting in 24-30 hours
    now = datetime.now(timezone.utc)
    window_start = now + timedelta(hours=24)
    window_end = now + timedelta(hours=30)

    meetings_container = get_cosmos_container("recall-meetings")

    # Query for upcoming meetings in the window
    query = f"""
    SELECT * FROM c
    WHERE c.status = 'scheduled'
    AND c.scheduled_start >= '{window_start.isoformat()}'
    AND c.scheduled_start <= '{window_end.isoformat()}'
    AND c.is_deleted = false
    """

    upcoming_meetings = list(meetings_container.query_items(
        query,
        enable_cross_partition_query=True
    ))

    logger.info(f"Found {len(upcoming_meetings)} meetings in 24-hour window")

    prep_service = MeetingPrepService()
    email_service = EmailService()
    prep_container = get_cosmos_container("recall-meeting-prep")

    sent_count = 0
    error_count = 0

    for meeting in upcoming_meetings:
        try:
            meeting_id = meeting["meeting_id"]
            user_id = meeting["user_id"]

            # Check if briefing already sent
            try:
                prep_record = prep_container.read_item(
                    item=f"prep_{meeting_id}",
                    partition_key=meeting_id
                )
                if prep_record.get("briefing_pack", {}).get("sent_at"):
                    logger.info(f"Briefing already sent for {meeting_id}")
                    continue
            except:
                pass  # No prep record yet

            # Check user settings
            settings_container = get_cosmos_container("recall-settings")
            try:
                user_settings = settings_container.read_item(
                    item=user_id,
                    partition_key=user_id
                )
                prep_enabled = user_settings.get("settings", {}).get("meeting_prep", {}).get("enabled", False)
                if not prep_enabled:
                    logger.info(f"Meeting prep disabled for user {user_id}")
                    continue
            except:
                logger.info(f"No settings found for {user_id}, skipping")
                continue

            # Get participants from calendar event or default to user
            participants = [user_id]  # TODO: Extract from calendar event

            # Generate briefing pack
            logger.info(f"Generating briefing pack for {meeting_id}")
            briefing_content = await prep_service.generate_briefing_pack(
                meeting_id=meeting_id,
                user_id=user_id,
                participants=participants,
                scheduled_start=meeting["scheduled_start"]
            )

            # Send email to each participant
            meeting_title = meeting.get("meeting_title", "Your Upcoming Meeting")

            for participant_email in participants:
                try:
                    success = await email_service.send_briefing_pack(
                        recipient_email=participant_email,
                        meeting_title=meeting_title,
                        briefing_content=briefing_content.dict()
                    )

                    if success:
                        logger.info(f"Briefing pack sent to {participant_email}")
                    else:
                        logger.error(f"Failed to send briefing to {participant_email}")
                except Exception as e:
                    logger.error(f"Error sending briefing to {participant_email}: {e}")

            # Store prep record
            prep_record = {
                "id": f"prep_{meeting_id}",
                "meeting_id": meeting_id,
                "user_id": user_id,
                "client_id": meeting.get("client_id", "default"),
                "scheduled_start": meeting["scheduled_start"],
                "participants": participants,
                "briefing_pack": {
                    "generated_at": datetime.utcnow().isoformat(),
                    "sent_at": datetime.utcnow().isoformat(),
                    "delivery_status": "sent",
                    "content": briefing_content.dict()
                },
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat()
            }

            prep_container.upsert_item(prep_record)
            sent_count += 1

        except Exception as e:
            logger.error(f"Failed to process meeting {meeting.get('meeting_id')}: {e}", exc_info=True)
            error_count += 1

    logger.info(f"Briefing pack delivery completed: {sent_count} sent, {error_count} errors")
```

**File**: `recall_send_briefing_packs/function.json`

```json
{
  "scriptFile": "__init__.py",
  "bindings": [
    {
      "name": "timer",
      "type": "timerTrigger",
      "direction": "in",
      "schedule": "0 0 10 * * *"
    }
  ]
}
```

---

## Phase 5: API Endpoints for Meeting Prep (Week 3)

### 5.1 Get Briefing Pack
**Function**: `recall_get_briefing_pack/`

```python
async def main(req: func.HttpRequest) -> func.HttpResponse:
    """GET /recall/prep/briefing/{meeting_id}"""
    meeting_id = req.route_params.get("meeting_id")
    user_id = req.params.get("user_id")

    # Fetch briefing pack from recall-meeting-prep container
    prep_container = get_cosmos_container("recall-meeting-prep")

    try:
        prep_record = prep_container.read_item(
            item=f"prep_{meeting_id}",
            partition_key=meeting_id
        )

        # Verify user has access
        if prep_record["user_id"] != user_id:
            return func.HttpResponse("Unauthorized", status_code=403)

        briefing_pack = prep_record.get("briefing_pack", {})

        return func.HttpResponse(
            json.dumps(briefing_pack),
            mimetype="application/json",
            status_code=200
        )
    except Exception as e:
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            mimetype="application/json",
            status_code=404
        )
```

### 5.2 Create Questionnaire
**Function**: `recall_create_questionnaire/`

```python
async def main(req: func.HttpRequest) -> func.HttpResponse:
    """POST /recall/prep/questionnaire/{meeting_id}"""
    meeting_id = req.route_params.get("meeting_id")

    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse("Invalid JSON", status_code=400)

    user_id = req_body.get("user_id")
    questions = req_body.get("questions", [])

    # Store questionnaire in prep record
    prep_container = get_cosmos_container("recall-meeting-prep")

    try:
        prep_record = prep_container.read_item(
            item=f"prep_{meeting_id}",
            partition_key=meeting_id
        )
    except:
        # Create new prep record
        prep_record = {
            "id": f"prep_{meeting_id}",
            "meeting_id": meeting_id,
            "user_id": user_id,
            "created_at": datetime.utcnow().isoformat()
        }

    prep_record["questionnaire"] = {
        "created_at": datetime.utcnow().isoformat(),
        "questions": questions,
        "responses": []
    }
    prep_record["updated_at"] = datetime.utcnow().isoformat()

    prep_container.upsert_item(prep_record)

    # TODO: Send questionnaire emails to participants

    return func.HttpResponse(
        json.dumps({"message": "Questionnaire created"}),
        mimetype="application/json",
        status_code=201
    )
```

### 5.3 Submit Questionnaire Response
**Function**: `recall_submit_questionnaire_response/`

```python
async def main(req: func.HttpRequest) -> func.HttpResponse:
    """POST /recall/prep/questionnaire/{meeting_id}/respond"""
    meeting_id = req.route_params.get("meeting_id")

    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse("Invalid JSON", status_code=400)

    participant_email = req_body.get("participant_email")
    desired_outcomes = req_body.get("desired_outcomes")
    blockers = req_body.get("blockers")
    action_item_updates = req_body.get("action_item_updates")

    # Store response
    prep_container = get_cosmos_container("recall-meeting-prep")

    try:
        prep_record = prep_container.read_item(
            item=f"prep_{meeting_id}",
            partition_key=meeting_id
        )
    except:
        return func.HttpResponse("Questionnaire not found", status_code=404)

    if "questionnaire" not in prep_record:
        return func.HttpResponse("Questionnaire not found", status_code=404)

    # Add response
    response = {
        "participant_email": participant_email,
        "submitted_at": datetime.utcnow().isoformat(),
        "desired_outcomes": desired_outcomes,
        "blockers": blockers,
        "action_item_updates": action_item_updates
    }

    prep_record["questionnaire"]["responses"].append(response)
    prep_record["updated_at"] = datetime.utcnow().isoformat()

    # Generate aggregated brief using AI
    # TODO: Implement AI aggregation

    prep_container.upsert_item(prep_record)

    return func.HttpResponse(
        json.dumps({"message": "Response submitted"}),
        mimetype="application/json",
        status_code=201
    )
```

### 5.4 Generate Agenda Suggestions
**Function**: `recall_suggest_agenda/`

```python
async def main(req: func.HttpRequest) -> func.HttpResponse:
    """POST /recall/prep/agenda-suggest"""
    try:
        req_body = req.get_json()
    except ValueError:
        return func.HttpResponse("Invalid JSON", status_code=400)

    user_id = req_body.get("user_id")
    participants = req_body.get("participants", [])
    meeting_context = req_body.get("context", "")

    prep_service = MeetingPrepService()

    # Find previous meetings with these participants
    previous_meetings = await prep_service._find_similar_meetings(
        participants,
        exclude_meeting_id="",
        limit=5
    )

    open_action_items = await prep_service._aggregate_open_action_items(
        previous_meetings
    )

    pending_decisions = await prep_service._extract_pending_decisions(
        previous_meetings
    )

    suggested_agenda = await prep_service._generate_suggested_agenda(
        previous_meetings,
        open_action_items,
        pending_decisions
    )

    return func.HttpResponse(
        json.dumps({
            "suggested_agenda": suggested_agenda,
            "context": {
                "previous_meetings_count": len(previous_meetings),
                "open_action_items_count": len(open_action_items),
                "pending_decisions_count": len(pending_decisions)
            }
        }),
        mimetype="application/json",
        status_code=200
    )
```

---

## Phase 6: Testing & Quality Assurance (Week 4)

### 6.1 Unit Tests
**File**: `tests/test_email_service.py`

```python
import pytest
from shared.email_service import EmailService

@pytest.mark.asyncio
async def test_send_briefing_pack():
    service = EmailService()

    result = await service.send_briefing_pack(
        recipient_email="test@example.com",
        meeting_title="Q1 Planning",
        briefing_content={
            "previous_meetings": [],
            "open_action_items": [],
            "pending_decisions": [],
            "suggested_agenda": ["Discuss Q1 goals"]
        }
    )

    assert result == True  # Mock returns success

@pytest.mark.asyncio
async def test_send_post_meeting_summary():
    service = EmailService()

    summary = EmailSummaryWriterSchema(
        subject="Meeting Summary: Q1 Planning",
        greeting="Hi team,",
        summary="We discussed Q1 priorities...",
        decisions=["Approved Q1 budget"],
        action_items=[],
        risks=[],
        next_steps=["Finalize roadmap"],
        closing="Best regards"
    )

    result = await service.send_post_meeting_summary(
        recipient_email="test@example.com",
        meeting_title="Q1 Planning",
        summary_content=summary
    )

    assert result == True
```

**File**: `tests/test_meeting_prep_service.py`

```python
@pytest.mark.asyncio
async def test_find_similar_meetings():
    service = MeetingPrepService()

    meetings = await service._find_similar_meetings(
        participants=["user1@example.com", "user2@example.com"],
        exclude_meeting_id="current_meeting",
        limit=5
    )

    assert isinstance(meetings, list)
    assert len(meetings) <= 5

@pytest.mark.asyncio
async def test_aggregate_open_action_items():
    service = MeetingPrepService()

    previous_meetings = [
        {"meeting_id": "meeting_1", "date": "2025-01-20T14:00:00Z"}
    ]

    items = await service._aggregate_open_action_items(previous_meetings)

    assert isinstance(items, list)
    # Verify items have required fields
    for item in items:
        assert "task" in item
        assert "assignee" in item
        assert "from_meeting_id" in item
```

### 6.2 Integration Tests
**File**: `tests/test_email_integration.py`

Test end-to-end email flow:
1. Create meeting
2. Complete meeting with AI extraction
3. Verify post-meeting emails sent
4. Verify email content matches expected schema

### 6.3 Mock Email Service
Create mock email service for testing to avoid actual email sends

---

## Phase 7: Documentation & Deployment (Week 4-5)

### 7.1 Update README.md
Add sections:
- Meeting Preparation Agent features
- Post-meeting email automation
- New API endpoints documentation
- Configuration guide

### 7.2 Create Migration Guide
Document steps to:
1. Add Resend API key to Key Vault
2. Create recall-meeting-prep container in Cosmos DB
3. Update user settings with new fields
4. Deploy new functions

### 7.3 Create Email Templates
Design professional HTML email templates with:
- Responsive design
- WebuildYourAI branding
- Clear action item formatting
- Links to meeting details

---

## Risk Assessment & Mitigation

### HIGH Risks

#### 1. Email Deliverability
**Risk**: Emails land in spam, sender reputation damaged
**Impact**: Users don't receive critical meeting information
**Mitigation**:
- Configure SPF, DKIM, DMARC records for webuildyourai.com domain
- Use established email service (Resend/SendGrid)
- Implement gradual rollout with monitoring
- Add unsubscribe links
- Monitor bounce rates and spam reports
- Use transactional email classification

#### 2. Historical Query Performance
**Risk**: Cross-partition queries on large datasets cause timeouts
**Impact**: Briefing generation fails or times out
**Mitigation**:
- Add pagination to historical queries
- Cache frequent participant group queries
- Implement query timeout handling
- Consider indexing optimization
- Use Cosmos DB read replicas if needed

#### 3. Participant Email Extraction ✅ RESOLVED
**Status**: Already implemented in preprocessing pipeline
**Implementation**:
- `recall_preprocess_transcript` extracts participants with emails from Recall.ai transcript data
- Participant schema includes: name, email, role
- Email-based participant matching (handles disconnect/reconnect scenarios)
- Data stored in `semantic_input.participants[]` in recall-preprocessed container
- Verified in lines 236-378 of `recall_preprocess_transcript/__init__.py`

### MEDIUM Risks

#### 4. Email Content Privacy
**Risk**: Sensitive meeting content exposed via email
**Impact**: Privacy violation, compliance issues
**Mitigation**:
- Respect anonymisation settings from user preferences
- Add option to disable email summaries
- Use secure email transmission (TLS)
- Add disclaimer to emails about confidentiality
- Allow users to opt-out

#### 5. Rate Limiting
**Risk**: Email service rate limits prevent delivery
**Impact**: Some users don't receive emails
**Mitigation**:
- Implement queue-based email sending with retry
- Use exponential backoff
- Monitor rate limit headers
- Upgrade email service plan if needed

#### 6. Timer Function Reliability
**Risk**: Timer function misses execution window
**Impact**: Briefings not sent on time
**Mitigation**:
- Add monitoring/alerts for timer function failures
- Implement catch-up logic to send missed briefings
- Use durable functions for guaranteed execution
- Add manual trigger option

### LOW Risks

#### 7. AI-Generated Agenda Quality
**Risk**: Suggested agendas are irrelevant or low-quality
**Impact**: Users ignore briefings
**Mitigation**:
- Use GPT-4o-mini for quality suggestions
- Add user feedback mechanism
- Allow manual agenda editing
- Make agenda suggestions optional

---

## Dependencies

### External Services
- **Azure Communication Services**: Email delivery (connection string required)
- **OpenAI API**: For agenda generation (already integrated)
- **Recall.ai API**: Calendar events and meeting metadata (already integrated)

### Azure Resources
- **Key Vault**: Store email API key
- **Cosmos DB**: New containers (recall-meeting-prep)
- **Service Bus**: Existing queues (may add email-delivery queue)

### Code Dependencies
- Existing Agent Builder workflow (email_summary_writer agent)
- Calendar integration (recall_sync_calendar_events)
- Meeting extraction pipeline

---

## Success Criteria

### Phase 3 (Post-Meeting Emails)
- ✅ 95%+ of completed meetings send emails successfully
- ✅ Emails delivered within 5 minutes of AI extraction completion
- ✅ Personalized action items per participant
- ✅ Email delivery tracking in Cosmos DB
- ✅ User settings respected (opt-out works)

### Phase 4-5 (Meeting Prep Agent)
- ✅ Briefing packs sent 24 hours before 90%+ of scheduled meetings
- ✅ Historical meeting analysis finds relevant past meetings
- ✅ Open action items correctly aggregated
- ✅ AI-generated agendas are contextually relevant
- ✅ Users can access briefing packs via API

### Phase 6 (Future Enhancements)
- 📋 Questionnaire system with 30%+ response rate (Phase 2)
- 📅 Smart scheduling suggestions available (included in MVP)
- ✅ Calendar integration for participant extraction (already implemented)

---

## Timeline Summary

| Week | Phase | Deliverables |
|------|-------|-------------|
| 1 | Email Foundation | Email service, templates, Key Vault config, DB schema |
| 2 | Post-Meeting Emails | Integration in AI extraction, email helpers, agent workflow update |
| 2-3 | Meeting Prep Core | Historical analyzer, briefing generation, timer function |
| 3 | API Endpoints | Briefing pack API, questionnaire API, agenda suggestions |
| 4 | Testing & QA | Unit tests, integration tests, mock services |
| 4-5 | Documentation | README updates, migration guide, email templates |

**Total Duration**: 4-5 weeks with proper testing and documentation

---

## Next Steps

1. **Confirm Email Provider**: Choose Resend vs SendGrid
2. **Design Email Templates**: Create professional HTML templates
3. **User Approval**: Get sign-off on this plan
4. **Begin Phase 1**: Start with email service foundation
5. **Parallel Track**: Work on Phase 3 (post-meeting emails) while building Phase 4 (prep agent)

---

## Questions for Clarification - ✅ ANSWERED

1. **Email Provider**: ✅ Azure Communication Services (ACS)
2. **Participant Extraction**: ✅ Already implemented in preprocessing pipeline (Recall.ai transcript data)
3. **Questionnaire Priority**: ✅ Phase 2 (not MVP)
4. **Smart Scheduling**: ✅ Include in MVP
5. **Scope Adjustment**: ✅ Implement both Meeting Prep Agent and Post-Meeting Emails
6. **Budget**: ✅ No concerns with ACS pricing

---

## Implementation Scope - CONFIRMED

### MVP Features (Weeks 1-4)
1. **Post-Meeting Email Automation** ✅
   - Automated emails sent after AI extraction completes
   - Personalized action items per participant
   - Uses existing email_summary_writer agent
   - Azure Communication Services integration

2. **Meeting Preparation Agent** ✅
   - 24-hour advance briefing packs
   - Historical meeting context analysis
   - Open action items aggregation
   - Pending decisions tracking
   - AI-generated agenda suggestions
   - Smart scheduling recommendations

### Phase 2 Features ✅ COMPLETED
- ✅ Pre-meeting questionnaire system
  - Create questionnaire API endpoint
  - Submit response API endpoint
  - Get questionnaire API endpoint
  - AI-powered response aggregation
  - Email invitations to participants
- ✅ Advanced smart scheduling analysis
  - Timezone consideration analysis
  - Workload balancing detection
  - Meeting fatigue detection
  - Scheduling conflict detection
  - Historical pattern analysis
- ✅ Enhanced email templates for questionnaires

---

## Implementation Complete 🎉

**Plan Status**: ✅ FULLY IMPLEMENTED

**Completed Features**:
1. ✅ Azure Communication Services email integration
2. ✅ Post-meeting email automation with personalization
3. ✅ Meeting preparation briefing packs (24-hour advance)
4. ✅ AI-powered agenda generation
5. ✅ Historical meeting analysis
6. ✅ Pre-meeting questionnaire system (Phase 2)
7. ✅ Advanced smart scheduling analyzer (Phase 2)
8. ✅ Comprehensive test suite (78 tests)
9. ✅ Complete documentation

**Deployment Status**:
- ✅ Phase 1 (MVP) - Deployed to sandbox-recall-uksouth
- ✅ Phase 2 (Enhanced Features) - Ready for deployment
