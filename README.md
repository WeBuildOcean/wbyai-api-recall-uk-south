# API Recall UKSouth - Function App

Azure Function App providing meeting transcription and AI extraction services via Recall.ai integration.

**Base URL (Production):** `https://app.webuildyourai.ai/recall`  
**Base URL (Staging):** `https://app-staging.webuildyourai.ai/recall`

---

## Architecture Overview

- **Runtime:** Python 3.12, Azure Functions V2
- **Route Prefix:** `/recall` (configured in host.json)
- **Authentication:** Function-level auth (most endpoints), Anonymous (webhook only)
- **Integrations:** Recall.ai API, Cosmos DB, Service Bus, Key Vault, OpenAI Agents, Azure Communication Services
- **Databases:**
  - `webuildyourai` (Cosmos): recall-meetings, recall-transcripts, recall-settings, recall-users, recall-templates, recall-meeting-prep, recall-email-delivery
  - `analytics` (Cosmos): recall-agent-actions

---

## HTTP Endpoints

### Bot Management

#### Create Bot
**POST** `/recall/bot`  
Creates a Recall.ai bot to join and record a meeting (on-demand or scheduled).

**Request:**
```json
{
  "user_email": "user@example.com",
  "meeting_url": "https://meet.google.com/xxx-yyyy-zzz",
  "meeting_platform": "google_meet",
  "join_at": "2025-10-21T10:00:00Z",
  "bot_config": {}
}
```

**Response (201):**
```json
{
  "message": "Bot created successfully",
  "bot_id": "uuid",
  "meeting_id": "meeting_user@example.com_1234567890",
  "status": "scheduled"
}
```

---

#### Delete Bot
**DELETE** `/recall/bot/{bot_id}`  
Removes a bot from a meeting before it completes.

**Response (200):**
```json
{
  "message": "Bot deleted successfully",
  "bot_id": "uuid"
}
```

---

#### Get Bot Status
**GET** `/recall/bot/{bot_id}/status`  
Retrieves current status of a bot (scheduled, in_progress, done, fatal).

**Response (200):**
```json
{
  "bot_id": "uuid",
  "status": "in_progress",
  "meeting_url": "https://meet.google.com/xxx-yyyy-zzz"
}
```

---

### Meeting Management

#### List Meetings
**GET** `/recall/meetings?user_email={email}`  
Lists all meetings for a user with filtering options.

**Query Parameters:**
- `user_email` (required): User's email address
- `status`: Filter by status (scheduled, in_progress, completed, failed)
- `limit`: Max results (default: 50)

**Response (200):**
```json
{
  "meetings": [
    {
      "meeting_id": "meeting_xxx",
      "user_email": "user@example.com",
      "bot_id": "uuid",
      "status": "completed",
      "meeting_platform": "google_meet",
      "scheduled_start": "2025-10-21T10:00:00Z"
    }
  ],
  "count": 10
}
```

---

#### Get Meeting Details
**GET** `/recall/meetings/{meeting_id}`  
Retrieves full details for a specific meeting.

**Response (200):**
```json
{
  "meeting_id": "meeting_xxx",
  "bot_id": "uuid",
  "user_email": "user@example.com",
  "meeting_url": "https://meet.google.com/xxx-yyyy-zzz",
  "meeting_title": "Weekly Standup",
  "status": "completed",
  "bot_status": "done",
  "scheduled_start": "2025-10-21T10:00:00Z",
  "actual_start": "2025-10-21T10:01:00Z",
  "actual_end": "2025-10-21T10:45:00Z"
}
```

---

#### List Completed Meetings
**GET** `/recall/completed_meetings?user_id={guid}`  
Lists completed meetings with transcripts for a user.

**Query Parameters:**
- `user_id` (required): User GUID
- `limit`: Max results (default: 50)

**Response (200):**
```json
{
  "meetings": [
    {
      "meeting_id": "meeting_xxx",
      "meeting_title": "Weekly Standup",
      "completed_at": "2025-10-21T10:45:00Z",
      "word_count": 5000,
      "has_extraction": true
    }
  ]
}
```

---

### Transcript Management

#### Get Transcript
**GET** `/recall/transcript/{meeting_id}`  
Retrieves the full transcript for a meeting.

**Response (200):**
```json
{
  "meeting_id": "meeting_xxx",
  "transcript_data": [
    {
      "speaker": "John Smith",
      "text": "Let's start the meeting",
      "timestamp": 0.5,
      "words": [{"text": "Let's", "start": 0.5, "end": 0.8}]
    }
  ],
  "participants": ["John Smith", "Jane Doe"],
  "word_count": 5000,
  "created_at": "2025-10-21T10:46:00Z"
}
```

---

#### Apply Template to Transcript
**POST** `/recall/transcript/{meeting_id}/apply-template`  
Applies an AI extraction template to a meeting transcript.

**Request:**
```json
{
  "template_id": "template_xxx",
  "user_id": "guid"
}
```

**Response (200):**
```json
{
  "message": "Template applied successfully",
  "extraction_id": "extraction_xxx",
  "status": "processing"
}
```

---

#### Get Extraction
**GET** `/recall/extraction/{meeting_id}`  
Retrieves AI-extracted insights from a meeting.

**Response (200):**
```json
{
  "meeting_id": "meeting_xxx",
  "extraction_results": {
    "summary": "Meeting summary...",
    "action_items": ["Task 1", "Task 2"],
    "key_decisions": ["Decision 1"]
  },
  "template_id": "template_xxx",
  "created_at": "2025-10-21T10:50:00Z"
}
```

---

### Template Management

#### Create Template
**POST** `/recall/templates`  
Creates a new AI extraction template.

**Request:**
```json
{
  "user_id": "guid",
  "client_id": "org-id",
  "template_name": "Weekly Standup Template",
  "prompt": "Extract action items and blockers",
  "output_schema": {
    "action_items": "array",
    "blockers": "array"
  }
}
```

**Response (201):**
```json
{
  "template_id": "template_xxx",
  "template_name": "Weekly Standup Template",
  "created_at": "2025-10-21T09:00:00Z"
}
```

---

#### List Templates
**GET** `/recall/templates?user_id={guid}`  
Lists all templates for a user.

**Response (200):**
```json
{
  "templates": [
    {
      "template_id": "template_xxx",
      "template_name": "Weekly Standup Template",
      "created_at": "2025-10-21T09:00:00Z"
    }
  ]
}
```

---

#### Get Template
**GET** `/recall/templates/{template_id}`  
Retrieves a specific template.

**Response (200):**
```json
{
  "template_id": "template_xxx",
  "template_name": "Weekly Standup Template",
  "prompt": "Extract action items and blockers",
  "output_schema": {"action_items": "array"},
  "created_at": "2025-10-21T09:00:00Z"
}
```

---

#### Update Template
**PATCH** `/recall/templates/{template_id}`  
Updates an existing template.

**Request:**
```json
{
  "template_name": "Updated Template Name",
  "prompt": "Updated prompt"
}
```

**Response (200):**
```json
{
  "message": "Template updated successfully",
  "template_id": "template_xxx"
}
```

---

#### Delete Template
**DELETE** `/recall/templates/{template_id}`  
Deletes a template.

**Response (200):**
```json
{
  "message": "Template deleted successfully"
}
```

---

### User Settings

#### Get Settings
**GET** `/recall/settings/{user_id}`  
Retrieves user's Recall settings.

**Response (200):**
```json
{
  "user_id": "guid",
  "settings": {
    "anonymisation": false,
    "default_template_id": "template_xxx",
    "auto_schedule_bots": true
  }
}
```

---

#### Update Settings
**PATCH** `/recall/settings/{user_id}`  
Updates user's Recall settings.

**Request:**
```json
{
  "settings": {
    "anonymisation": true,
    "auto_schedule_bots": false
  }
}
```

**Response (200):**
```json
{
  "message": "Settings updated successfully",
  "user_id": "guid"
}
```

---

### Calendar Integration

#### Initialize OAuth
**POST** `/recall/calendar/oauth/init`  
Initiates OAuth flow for calendar connection (Microsoft 365 or Google Calendar).

**Request:**
```json
{
  "user_id": "guid",
  "client_id": "org-id",
  "provider": "google_calendar",
  "redirect_uri": "https://app.webuildyourai.ai/calendar/callback"
}
```

**Response (200):**
```json
{
  "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?...",
  "state": "state_token_xxx"
}
```

---

#### OAuth Callback
**GET** `/recall/calendar/oauth/callback?code={code}&state={state}`  
Handles OAuth callback and completes calendar connection.

**Response (302):** Redirects to frontend with success/error

---

#### Disconnect Calendar
**DELETE** `/recall/calendar/disconnect?user_id={guid}`  
Disconnects user's calendar integration.

**Response (200):**
```json
{
  "message": "Calendar disconnected successfully",
  "user_id": "guid"
}
```

---

#### Get Calendar Profiles
**GET** `/recall/calendar-profiles/{user_id}`  
Lists all connected calendar profiles for a user.

**Response (200):**
```json
{
  "profiles": [
    {
      "calendar_id": "cal_xxx",
      "provider": "google_calendar",
      "email": "user@gmail.com",
      "status": "connected",
      "created_at": "2025-10-20T12:00:00Z"
    }
  ]
}
```

---

#### List Calendar Events
**GET** `/recall/calendar/events?user_id={guid}&start_date={iso}&end_date={iso}`  
Lists calendar events with meeting URLs.

**Query Parameters:**
- `user_id` (required): User GUID
- `start_date`: ISO datetime (default: now)
- `end_date`: ISO datetime (default: 7 days from now)

**Response (200):**
```json
{
  "events": [
    {
      "event_id": "event_xxx",
      "title": "Weekly Standup",
      "start_time": "2025-10-21T10:00:00Z",
      "end_time": "2025-10-21T10:30:00Z",
      "meeting_url": "https://meet.google.com/xxx-yyyy-zzz",
      "bot_scheduled": false
    }
  ]
}
```

---

#### Schedule Bot for Event
**POST** `/recall/calendar/event/{event_id}/bot`  
Schedules a bot for a specific calendar event.

**Request:**
```json
{
  "user_id": "guid",
  "bot_config": {}
}
```

**Response (201):**
```json
{
  "message": "Bot scheduled for event",
  "bot_id": "uuid",
  "event_id": "event_xxx"
}
```

---

#### Remove Bot from Event
**DELETE** `/recall/calendar/event/{event_id}/bot?user_id={guid}`  
Removes scheduled bot from a calendar event.

**Response (200):**
```json
{
  "message": "Bot removed from event",
  "event_id": "event_xxx"
}
```

---

### Meeting Preparation Agent

#### Get Briefing Pack
**GET** `/recall/prep/briefing-pack/{meeting_id}?user_id={guid}`
Retrieves pre-meeting briefing pack with historical context and AI-generated agenda.

**Query Parameters:**
- `user_id` (required): User GUID requesting the briefing pack

**Response (200):**
```json
{
  "meeting_id": "meeting_xxx",
  "user_id": "guid",
  "participants": ["user1@example.com", "user2@example.com"],
  "scheduled_start": "2026-02-03T14:00:00Z",
  "briefing_pack": {
    "previous_meetings": [
      {
        "id": "meeting_abc",
        "title": "Q4 Planning",
        "date": "2026-01-15T10:00:00Z",
        "participants": ["user1@example.com", "user2@example.com"],
        "summary": "Discussed Q4 goals and budget"
      }
    ],
    "open_action_items": [
      {
        "task": "Review budget proposal",
        "assignee": "John Doe",
        "due_date": "2026-02-10",
        "status": "open",
        "from_meeting": "meeting_abc"
      }
    ],
    "pending_decisions": [
      {
        "decision": "Approve Q1 marketing budget",
        "context": "Requires executive approval",
        "from_meeting": "meeting_abc",
        "status": "pending"
      }
    ],
    "suggested_agenda": [
      "Review previous action items",
      "Discuss Q1 planning",
      "Budget approval decision",
      "Team updates and blockers"
    ],
    "smart_scheduling_suggestions": {
      "typical_meeting_time": "14:00",
      "average_duration_minutes": 45,
      "participant_overlap": 2,
      "recommendation": "Good meeting time based on historical patterns"
    }
  },
  "created_at": "2026-02-02T14:00:00Z",
  "updated_at": "2026-02-02T14:00:00Z"
}
```

**Authorization:**
- User must be meeting owner or participant
- Returns 403 Forbidden if unauthorized

---

#### Suggest Agenda
**POST** `/recall/prep/agenda-suggest`
Generates AI-powered agenda suggestions based on historical meetings and context.

**Request:**
```json
{
  "user_id": "guid",
  "participants": ["user1@example.com", "user2@example.com"],
  "meeting_context": {
    "title": "Q1 Planning Meeting",
    "description": "Discuss Q1 goals and budget",
    "duration_minutes": 60
  }
}
```

**Response (200):**
```json
{
  "suggested_agenda": [
    "Review previous meeting action items",
    "Discuss Q1 strategic goals",
    "Budget approval and allocation",
    "Team updates and resource planning",
    "Next steps and action items"
  ],
  "context": {
    "previous_meetings_count": 5,
    "open_action_items_count": 3,
    "pending_decisions_count": 2,
    "generated_at": "2026-02-02T14:00:00Z"
  }
}
```

---

### Utility Endpoints

#### Generate Prompt
**POST** `/recall/generate-prompt`  
Generates an AI extraction prompt using OpenAI Agents.

**Request:**
```json
{
  "user_input": "Extract action items and decisions",
  "context": "Weekly team standup meeting"
}
```

**Response (200):**
```json
{
  "generated_prompt": "# Action Items Extraction\n\n...",
  "output_schema": {
    "action_items": "array",
    "decisions": "array"
  }
}
```

---

#### Webhook Handler
**POST** `/recall/webhook`  
Receives webhooks from Recall.ai (Svix signature verification required).

**Auth:** Anonymous (verified via Svix signature)

**Events Handled:**
- `bot.done` - Bot finished, transcript ready
- `bot.fatal` - Bot failed to join
- `bot.recording_permission_denied` - Recording denied by host
- `bot.in_call_recording` - Bot actively recording
- `bot.in_waiting_room` - Bot waiting for admission
- `transcript.done` - Transcript generation complete
- `transcript.failed` - Transcript generation failed
- `calendar.sync_events` - Calendar events updated
- `calendar.update` - Calendar status changed
- `slack_team.invited` - Slack workspace connected
- `slack_team.access_revoked` - Slack workspace disconnected

**Response (200):** `OK`

---

#### CORS Options Handler
**OPTIONS** `/recall/{*path}`  
Handles CORS preflight requests for all recall routes.

**Response (200):** Headers configured for CORS

---

## Background Jobs

### Timer Triggers

#### Schedule Upcoming Bots
**Schedule:** Every 5 minutes (`0 */5 * * * *`)  
Automatically schedules bots for upcoming calendar meetings (next 60 minutes).

---

#### Sync Calendar Events
**Schedule:** Every 30 minutes (`0 */30 * * * *`)
Syncs calendar events from connected calendars and schedules urgent bots.

---

#### Send Briefing Packs
**Schedule:** Daily at 10:00 AM UTC (`0 0 10 * * *`)
Sends pre-meeting briefing packs to users 24-30 hours before scheduled meetings.

**Behavior:**
- Queries meetings scheduled 24-30 hours in the future
- Checks user settings for meeting_prep enabled
- Generates briefing pack with historical context
- Sends email via Azure Communication Services
- Tracks delivery status in Cosmos DB
- Prevents duplicate sends

---

### Service Bus Triggers

#### Preprocess Transcript
**Queue:** `recall-preprocessing`  
**Trigger:** Service Bus message  
Preprocesses transcripts after meeting completion (cleanup, formatting).

---

#### Process AI Extraction
**Queue:** `recall-extraction`
**Trigger:** Service Bus message
Executes AI extraction on transcripts using OpenAI Agents. After extraction completes, automatically sends personalized post-meeting summary emails to all participants.

**Post-Meeting Email Features:**
- Personalized action items per participant
- Complete meeting summary
- Key decisions and takeaways
- Recommendations for next steps
- Sent via Azure Communication Services
- Delivery tracking in Cosmos DB

---

## Data Models

### Meeting Record
```json
{
  "id": "meeting_xxx",
  "meeting_id": "meeting_xxx",
  "user_id": "guid",
  "client_id": "org-id",
  "bot_id": "uuid",
  "calendar_event_id": "event_xxx",
  "meeting_url": "https://meet.google.com/xxx",
  "meeting_title": "Weekly Standup",
  "meeting_platform": "google_meet",
  "status": "completed",
  "bot_status": "done",
  "bot_scheduled": true,
  "scheduled_start": "2025-10-21T10:00:00Z",
  "actual_start": "2025-10-21T10:01:00Z",
  "actual_end": "2025-10-21T10:45:00Z",
  "is_deleted": false,
  "created_at": "2025-10-20T15:00:00Z",
  "updated_at": "2025-10-21T10:46:00Z"
}
```

### Transcript Record
```json
{
  "id": "transcript_meeting_xxx",
  "meeting_id": "meeting_xxx",
  "user_id": "guid",
  "client_id": "org-id",
  "bot_id": "uuid",
  "transcript_data": [...],
  "participants": ["John Smith", "Jane Doe"],
  "word_count": 5000,
  "created_at": "2025-10-21T10:46:00Z"
}
```

### Template Record
```json
{
  "id": "template_xxx",
  "template_id": "template_xxx",
  "user_id": "guid",
  "client_id": "org-id",
  "template_name": "Weekly Standup",
  "prompt": "Extract action items...",
  "output_schema": {},
  "is_deleted": false,
  "created_at": "2025-10-20T09:00:00Z"
}
```

### Settings Record
```json
{
  "id": "guid",
  "user_id": "guid",
  "client_id": "org-id",
  "settings": {
    "anonymisation": false,
    "default_template_id": "template_xxx",
    "auto_schedule_bots": true,
    "meeting_prep": {
      "enabled": true,
      "briefing_timing_hours": 24,
      "email_notifications": true,
      "include_historical_context": true,
      "auto_generate_agenda": true
    },
    "post_meeting_emails": {
      "enabled": true,
      "send_to_all_participants": true,
      "personalize_action_items": true
    }
  },
  "created_at": "2025-10-20T12:00:00Z",
  "updated_at": "2025-10-21T09:00:00Z"
}
```

### Calendar User Record
```json
{
  "id": "guid",
  "user_id": "guid",
  "client_id": "org-id",
  "calendar_id": "cal_xxx",
  "calendar_provider": "google_calendar",
  "calendar_email": "user@gmail.com",
  "calendar_connected": true,
  "calendar_status": "connected",
  "created_at": "2025-10-20T12:00:00Z",
  "updated_at": "2025-10-21T09:00:00Z"
}
```

---

## Key Vault Secrets

Required secrets (hyphenated naming convention):
- `RECALL-API-KEY` - Recall.ai API key
- `RECALL-WEBHOOK-SECRET` - Svix webhook signature secret
- `GOOGLE-OAUTH-CLIENT-ID` - Google Calendar OAuth client ID
- `GOOGLE-OAUTH-CLIENT-SECRET` - Google Calendar OAuth secret
- `MICROSOFT-OAUTH-CLIENT-ID` - Microsoft 365 OAuth client ID
- `MICROSOFT-OAUTH-CLIENT-SECRET` - Microsoft 365 OAuth secret
- `SERVICE-BUS-CONN` - Azure Service Bus connection string
- `OPENAI-API-KEY` - OpenAI API key for AI extraction
- `ACS-CONN` - Azure Communication Services connection string
- `ACS-EMAIL-SENDER` - Sender email address (e.g., DoNotReply@xxx.azurecomm.net)

---

## CORS Configuration

Configured in `host.json`:
```json
{
  "extensions": {
    "http": {
      "routePrefix": ""
    }
  }
}
```

CORS headers set in function responses:
- `Access-Control-Allow-Origin: *`
- `Access-Control-Allow-Methods: GET, POST, PATCH, DELETE, OPTIONS`
- `Access-Control-Allow-Headers: Content-Type, Authorization`

---

## Environment Variables

- `COSMOS_ENDPOINT` - Cosmos DB endpoint URL
- `COSMOS_KEY` - Cosmos DB primary key
- `KEY_VAULT_NAME` - Azure Key Vault name
- `APPLICATIONINSIGHTS_CONNECTION_STRING` - App Insights connection
- `SERVICE_BUS_CONN` - Service Bus connection (also in Key Vault)

---

## Error Handling

All endpoints return consistent error responses:

**400 Bad Request:**
```json
{
  "error": "Invalid request body",
  "details": "user_id is required"
}
```

**401 Unauthorized:**
```json
{
  "error": "Authentication failed",
  "details": "Invalid function key"
}
```

**404 Not Found:**
```json
{
  "error": "Resource not found",
  "details": "Meeting meeting_xxx does not exist"
}
```

**500 Internal Server Error:**
```json
{
  "error": "Internal server error",
  "details": "Failed to connect to Cosmos DB"
}
```

---

## Logging

Structured logging with correlation IDs:
```python
log_structured(
    correlation_id="meeting_xxx",
    event_type="bot_created",
    data={"bot_id": "uuid", "user_id": "guid"}
)
```

**Log Levels:**
- Production: `Warning` (minimal logging)
- Sandbox: `Information` (detailed logging)

---

## Testing

Import `Recall_API_Complete.postman_collection.json` for comprehensive endpoint testing.

**Test Workflow:**
1. Initialize OAuth → Connect calendar
2. List calendar events
3. Schedule bot for event
4. Wait for meeting completion
5. Retrieve transcript
6. Apply template for AI extraction
7. Retrieve extraction results

---

## Deployment

**Production:** `https://app.webuildyourai.ai/recall`  
**Staging:** `https://app-staging.webuildyourai.ai/recall`

**CI/CD:** GitHub Actions workflows in `.github/workflows/`
- `deploy-production.yml` - Deploys to production on main branch
- `deploy-sandbox.yml` - Deploys to staging on sandbox branch

---

## Dependencies

Core packages (see `requirements.txt`):
- `azure-functions` - Azure Functions runtime
- `azure-cosmos` - Cosmos DB client
- `azure-keyvault-secrets` - Key Vault access
- `azure-servicebus` - Service Bus messaging
- `httpx` - HTTP client for Recall.ai API
- `pydantic` - Data validation
- `openai-agents` - OpenAI Agents SDK
- `svix` - Webhook signature verification

---

## Support

**Logs:** Azure Application Insights (search for `[RECALL]` prefix)  
**Monitoring:** Azure Portal → Function App → Metrics  
**Database:** Cosmos DB → `webuildyourai` database

---

**Last Updated:** 2025-12-09  
**Version:** 2.0 (Python 3.12, Azure Functions V2)
