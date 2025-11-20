# Recall.ai Integration API Documentation

## Overview

This document describes all HTTP endpoints and background processes available in the Recall.ai Transcription Service.

**Base URL (Production):** `https://recall-uksouth.azurewebsites.net/api`  
**Base URL (Local Development):** `http://localhost:7071/api`

**Authentication:** All endpoints require appropriate authentication (typically via Azure AD JWT tokens or API Management subscription keys).

**Multi-Tenancy:** All endpoints support `client_id` for organization-level isolation. Users are identified by `user_id` (typically their email address).

**Multi-Calendar Support:** Users can connect multiple calendars (Google Calendar + Microsoft Outlook) simultaneously. Calendar records are stored separately with provider-specific record IDs.

---

## Table of Contents

1. [Meeting Bot Management](#meeting-bot-management) (5 endpoints)
2. [Calendar Integration](#calendar-integration) (7 endpoints)
3. [Transcript Management](#transcript-management) (2 endpoints)
4. [AI Template Management](#ai-template-management) (5 endpoints)
5. [Webhook Handler](#webhook-handler) (1 endpoint)
6. [Background Processes](#background-processes) (2 timer triggers)
7. [Database Schema](#database-schema)
8. [Integration Workflows](#integration-workflows)

---

## Meeting Bot Management

### 1. Create Bot (On-Demand or Scheduled)

**Endpoint:** `POST /bot`

**Description:** Launches a Recall.ai transcription bot into a meeting on-demand or schedules it for future join.

**Request Body:**
```json
{
  "user_email": "user@example.com",
  "meeting_url": "https://meet.google.com/xxx-yyyy-zzz",
  "meeting_platform": "google_meet",
  "join_at": "2025-11-15T10:00:00Z",
  "bot_config": {
    "bot_name": "Custom Bot Name",
    "recording_mode": "speaker_view"
  }
}
```

**Required Fields:**
- `user_email` (string) - User identifier

**Optional Fields:**
- `meeting_url` (string) - Meeting URL to join
- `meeting_platform` (string) - Platform identifier (default: "unknown")
- `join_at` (ISO datetime) - Scheduled join time (if <10 mins, joins immediately)
- `bot_config` (object) - Override default bot configuration

**Response (201 Created):**
```json
{
  "message": "Bot created successfully",
  "bot_id": "bot_abc123",
  "meeting_id": "meeting_user@example.com_1730000000.123",
  "status": "scheduled"
}
```

**Error Responses:**
- `400`: Missing required fields or invalid JSON
- `500`: Recall.ai API error or database failure

**Implementation Notes:**
- Uses Recall.ai V1 API: `POST /api/v1/bot`
- Stores meeting record in `recall-meetings` container
- Bot name defaults to "WebuildYourAI -- AI Transcription"
- If `join_at` is >= 10 minutes in future, bot is scheduled; otherwise joins immediately

---

### 2. Delete/Cancel Bot

**Endpoint:** `DELETE /bot/{bot_id}`

**Description:** Cancels a scheduled bot or stops an ongoing bot.

**Path Parameters:**
- `bot_id` (string, required) - Bot ID from Create Bot response

**Response (200 OK):**
```json
{
  "message": "Bot deleted successfully"
}
```

**Error Responses:**
- `400`: Missing bot_id
- `500`: Recall.ai API error

**Implementation Notes:**
- Uses Recall.ai V1 API: `DELETE /api/v1/bot/{bot_id}`
- Updates associated meeting status to "cancelled"

---

### 3. Get Bot Status

**Endpoint:** `GET /bot/{bot_id}/status`

**Description:** Returns current status of a bot instance.

**Path Parameters:**
- `bot_id` (string, required)

**Response (200 OK):**
```json
{
  "bot_id": "bot_abc123",
  "status": "done",
  "meeting_url": "https://meet.google.com/xxx",
  "join_at": "2025-11-15T10:00:00Z",
  "status_changes": [
    {"code": "ready", "created_at": "2025-11-15T09:59:00Z"},
    {"code": "joining_call", "created_at": "2025-11-15T10:00:15Z"},
    {"code": "in_call_recording", "created_at": "2025-11-15T10:00:45Z"},
    {"code": "done", "created_at": "2025-11-15T11:30:12Z"}
  ],
  "recording_ready": true,
  "transcript_available": true
}
```

**Implementation Notes:**
- Uses Recall.ai V1 API: `GET /api/v1/bot/{bot_id}`
- Extracts status information from bot details

---

### 4. List User's Meetings

**Endpoint:** `GET /meetings`

**Description:** Returns list of meetings for a user, optionally filtered by status.

**Query Parameters:**
- `user_id` (string, required) - User identifier (email)
- `client_id` (string, required) - Organization identifier (default: "default")
- `status` (string, optional) - Filter: scheduled, in_progress, completed, failed, cancelled
- `limit` (string, optional) - Max results (default: "50")

**Response (200 OK):**
```json
{
  "user_id": "user@example.com",
  "client_id": "default",
  "count": 15,
  "meetings": [
    {
      "id": "meeting_123",
      "meeting_id": "meeting_123",
      "user_id": "user@example.com",
      "client_id": "default",
      "bot_id": "bot_abc123",
      "meeting_url": "https://zoom.us/j/123456789",
      "meeting_platform": "zoom",
      "scheduled_start": "2025-11-15T10:00:00Z",
      "status": "completed",
      "created_at": "2025-11-14T15:30:00Z",
      "updated_at": "2025-11-15T11:30:12Z"
    }
  ]
}
```

**Error Responses:**
- `400`: Missing user_id
- `500`: Database error

**Implementation Notes:**
- Queries `recall-meetings` container with cross-partition query
- Filters by `user_id`, `client_id`, and optional `status`

---

### 5. Get Meeting Details

**Endpoint:** `GET /meetings/{meeting_id}`

**Description:** Returns meeting details, transcript, and AI extraction results.

**Path Parameters:**
- `meeting_id` (string, required)

**Query Parameters:**
- `user_id` (string, required) - For authorization
- `client_id` (string, required) - Organization identifier

**Response (200 OK):**
```json
{
  "meeting": {
    "id": "meeting_123",
    "meeting_id": "meeting_123",
    "user_id": "user@example.com",
    "client_id": "default",
    "bot_id": "bot_abc123",
    "meeting_url": "https://zoom.us/j/123456789",
    "meeting_platform": "zoom",
    "status": "completed",
    "created_at": "2025-11-15T09:55:00Z"
  },
  "transcript": {
    "id": "transcript_meeting_123",
    "meeting_id": "meeting_123",
    "bot_id": "bot_abc123",
    "user_id": "user@example.com",
    "participants": ["Alice", "Bob", "Carol"],
    "word_count": 2450,
    "transcript_data": [
      {
        "speaker": "Alice",
        "words": [
          {"text": "Hello", "start_timestamp": 2.18, "end_timestamp": 2.54},
          {"text": "everyone", "start_timestamp": 2.60, "end_timestamp": 3.10}
        ]
      }
    ],
    "ai_extraction_results": {
      "summary": "Meeting summary...",
      "action_items": ["Item 1", "Item 2"],
      "key_decisions": ["Decision 1"]
    },
    "created_at": "2025-11-15T11:30:15Z"
  }
}
```

**Error Responses:**
- `400`: Missing user_id or client_id
- `403`: Access denied (meeting belongs to different user/client)
- `404`: Meeting not found
- `500`: Database error

**Implementation Notes:**
- Reads from `recall-meetings` and `recall-transcripts` containers
- Verifies user owns the meeting via `user_id` and `client_id`

---

## Calendar Integration

### 6. Initiate Calendar OAuth Flow

**Endpoint:** `POST /calendar/oauth/init`

**Description:** Initiates OAuth flow for connecting user's Google Calendar or Microsoft Outlook calendar using our enterprise multi-tenant application.

**Request Body:**
```json
{
  "user_id": "user@example.com",
  "client_id": "OrgID",
  "provider": "google_calendar"
}
```

**Required Fields:**
- `user_id` (string) - User identifier
- `client_id` (string) - Organization identifier
- `provider` (string) - Must be "google_calendar" or "microsoft_outlook"

**Response (200 OK):**
```json
{
  "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?client_id=...",
  "state": "uuid-state-token",
  "provider": "google_calendar"
}
```

**User Action:** Redirect user's browser to `authorization_url`.

**Error Responses:**
- `400`: Invalid provider or missing fields
- `500`: Database error or secret retrieval failure

**Implementation Notes:**
- Uses enterprise multi-tenant OAuth app (same client_id/secret for all users)
- Stores OAuth state in `recall-users` container with 10-minute expiry
- Fixed redirect URI: `https://recall-uksouth.azurewebsites.net/api/calendar/oauth/callback`
- Google: Uses `/o/oauth2/v2/auth` endpoint with `access_type=offline` and `prompt=consent`
- Microsoft: Uses `/common/oauth2/v2.0/authorize` for multi-tenant support

---

### 7. Calendar OAuth Callback

**Endpoint:** `GET /calendar/oauth/callback`

**Description:** Handles OAuth callback from Google/Microsoft. Exchanges authorization code for tokens, creates Recall calendar integration, and triggers immediate calendar sync.

**Query Parameters:**
- `code` (string) - Authorization code from OAuth provider
- `state` (string) - State token from init endpoint
- `error` (string, optional) - Error from OAuth provider

**Response (200 OK - HTML):**
```html
<html>
  <head><title>Calendar Connected</title></head>
  <body>
    <h2 class="success">✓ Calendar Connected Successfully!</h2>
    <p>Your Google Calendar / Microsoft Outlook calendar has been linked.</p>
    <p>Redirecting you back to the application...</p>
    <script>
      setTimeout(function() {
        window.location.href = 'https://app.webuildyourai.ai/assistant/agent?calendar_connected=true';
      }, 2000);
    </script>
  </body>
</html>
```

**Error Responses:**
- `400`: OAuth error, invalid state, or expired state
- `500`: Token exchange failure or Recall.ai API error

**Implementation Notes:**
- Validates state token from Cosmos DB
- Exchanges code for access_token and refresh_token
- Calls Recall.ai V2 API: `POST /api/v2/calendars/` with our OAuth credentials + user's refresh token
- Creates provider-specific calendar record (e.g., `google_user@example.com` or `microsoft_user@example.com`)
- Triggers immediate calendar sync after successful connection
- Redirects to frontend with `calendar_connected=true` query parameter

---

### 8. Disconnect Calendar

**Endpoint:** `DELETE /calendar/disconnect`

**Description:** Disconnects a specific user calendar and removes all future scheduled bots.

**Query Parameters:**
- `user_id` (string, required) - User identifier
- `client_id` (string, required) - Organization identifier
- `calendar_id` (string, required) - Specific calendar ID to disconnect

**Response (200 OK):**
```json
{
  "message": "Calendar disconnected successfully",
  "calendar_id": "cal_abc123",
  "calendar_provider": "google_calendar",
  "meetings_cancelled": 5
}
```

**Error Responses:**
- `400`: Missing parameters
- `404`: Calendar not found or access denied
- `500`: Recall.ai API error

**Implementation Notes:**
- Uses Recall.ai V1 API: `DELETE /api/v1/calendars/{calendar_id}`
- Deletes calendar-specific record from `recall-users` container
- Cancels all future meetings associated with that calendar
- Supports multi-calendar: user can disconnect Google while keeping Microsoft connected

---

### 9. List Calendar Events

**Endpoint:** `GET /calendar/events`

**Description:** Returns upcoming calendar events from connected calendars, enriched with bot scheduling status.

**Query Parameters:**
- `user_id` (string, required) - User identifier
- `client_id` (string, required) - Organization identifier
- `calendar_provider` (string, optional) - Filter by provider: "google_calendar" or "microsoft_outlook"

**Response (200 OK):**
```json
{
  "events": [
    {
      "event_id": "event_abc123",
      "calendar_id": "cal_abc123",
      "start_time": "2025-11-15T14:00:00Z",
      "end_time": "2025-11-15T15:00:00Z",
      "platform": "google_calendar",
      "platform_id": "platform_event_123",
      "meeting_platform": "google_meet",
      "meeting_url": "https://meet.google.com/xxx-yyyy-zzz",
      "ical_uid": "unique_ical_id",
      "is_deleted": false,
      "bot_scheduled": true,
      "bot_status": "scheduled",
      "meeting_id": "event_abc123",
      "recall_bots": [
        {
          "bot_id": "bot_xyz789",
          "start_time": "2025-11-15T13:58:00Z",
          "deduplication_key": "user@example.com_event_abc123"
        }
      ],
      "created_at": "2025-11-10T10:00:00Z",
      "updated_at": "2025-11-14T15:30:00Z"
    }
  ],
  "count": 8,
  "calendar_ids": ["cal_abc123", "cal_def456"]
}
```

**Error Responses:**
- `400`: Missing user_id or client_id
- `404`: No calendars connected
- `500`: Recall.ai API error

**Implementation Notes:**
- Uses Recall.ai V2 API: `GET /api/v2/calendar-events/?calendar_id={id}`
- Queries all connected calendars (Google + Microsoft) unless filtered
- Enriches events with bot scheduling status from `recall-meetings` container
- Returns complete V2 event structure including `bots` array from Recall

---

### 10. Get Calendar Profiles

**Endpoint:** `GET /calendar-profiles/{user_id}`

**Description:** Retrieves all connected calendar profiles for a user.

**Path Parameters:**
- `user_id` (string, required) - User identifier

**Query Parameters:**
- `client_id` (string, required) - Organization identifier

**Headers:**
- `x-correlation-id` (string, optional) - Request correlation ID for tracking

**Response (200 OK):**
```json
{
  "user_id": "user@example.com",
  "profiles": [
    {
      "record_id": "google_user@example.com",
      "calendar_id": "cal_abc123",
      "platform": "google_calendar",
      "is_active": true,
      "created_at": "2025-01-15T10:30:00Z",
      "last_synced": "2025-11-04T08:00:00Z"
    },
    {
      "record_id": "microsoft_user@example.com",
      "calendar_id": "cal_def456",
      "platform": "microsoft_outlook",
      "is_active": true,
      "created_at": "2025-02-20T14:15:00Z",
      "last_synced": "2025-11-04T07:45:00Z"
    }
  ],
  "count": 2
}
```

**Response (200 OK - No Profiles):**
```json
{
  "user_id": "newuser@example.com",
  "profiles": [],
  "count": 0
}
```

**Error Responses:**
- `400`: Missing user_id or client_id
- `500`: Database error

**Implementation Notes:**
- Queries `recall-users` container for records with IDs matching `google_{user_id}` or `microsoft_{user_id}`
- Returns only calendars where `calendar_connected = true`
- Used by frontend to display connected calendars and manage connections

---

### 11. Schedule Bot for Calendar Event

**Endpoint:** `POST /calendar/event/{event_id}/bot`

**Description:** Manually schedules bot to join a specific calendar event (user-triggered from UI).

**Path Parameters:**
- `event_id` (string, required) - Calendar event ID

**Request Body:**
```json
{
  "user_id": "user@example.com",
  "client_id": "default"
}
```

**Required Fields:**
- `user_id` (string) - User identifier
- `client_id` (string) - Organization identifier

**Response (200 OK):**
```json
{
  "message": "Bot scheduled successfully",
  "bot_id": "bot_abc123",
  "meeting_id": "event_abc123",
  "event_id": "event_abc123"
}
```

**Error Responses:**
- `400`: Missing parameters
- `403`: Access denied
- `404`: Calendar event not found in meetings
- `500`: Recall.ai API error

**Implementation Notes:**
- Uses Recall.ai V2 API: `POST /api/v2/calendar-events/{event_id}/bot/`
- Sends deduplication_key to prevent duplicate bots: `{user_id}_{event_id}`
- Updates meeting record with `bot_scheduled: true` and bot details
- Recall's managed scheduling automatically handles event updates/rescheduling

---

### 12. Remove Bot from Calendar Event

**Endpoint:** `DELETE /calendar/event/{event_id}/bot`

**Description:** Removes scheduled bot from a calendar event.

**Path Parameters:**
- `event_id` (string, required)

**Query Parameters:**
- `user_email` (string, required) - Legacy parameter name for user identifier

**Response (200 OK):**
```json
{
  "message": "Bot removed from calendar event",
  "event_id": "event_abc123"
}
```

**Error Responses:**
- `400`: Missing parameters or calendar not connected
- `404`: User not found
- `500`: Recall.ai API error

**Implementation Notes:**
- Uses Recall.ai V2 API: `DELETE /api/v2/calendar-events/{event_id}/bots/`
- Updates meeting status to "cancelled" in Cosmos DB

---

## Transcript Management

### 13. Get Transcript

**Endpoint:** `GET /transcript/{meeting_id}`

**Description:** Returns stored transcript and AI extraction results for a meeting.

**Path Parameters:**
- `meeting_id` (string, required)

**Response (200 OK):**
```json
{
  "meeting_id": "meeting_123",
  "bot_id": "bot_abc123",
  "user_email": "user@example.com",
  "participants": ["Alice", "Bob"],
  "word_count": 2450,
  "transcript_data": [
    {
      "speaker": "Alice",
      "words": [
        {"text": "Hello", "start_timestamp": 2.18, "end_timestamp": 2.54},
        {"text": "everyone", "start_timestamp": 2.60, "end_timestamp": 3.10}
      ]
    }
  ],
  "ai_extraction_results": {
    "summary": "Meeting summary...",
    "action_items": ["Item 1", "Item 2"]
  },
  "created_at": "2025-11-15T11:30:15Z"
}
```

**Error Responses:**
- `400`: Missing meeting_id
- `404`: Transcript not found
- `500`: Database error

**Implementation Notes:**
- Reads from `recall-transcripts` container
- Returns transcript data + AI extraction results generated during webhook processing

---

### 14. Apply Template to Existing Transcript

**Endpoint:** `POST /transcript/{meeting_id}/apply-template`

**Description:** Applies a custom AI extraction template to an existing transcript for reprocessing.

**Path Parameters:**
- `meeting_id` (string, required)

**Request Body:**
```json
{
  "template_id": "template_uuid_123",
  "user_id": "user@example.com"
}
```

**Required Fields:**
- `template_id` (string) - AI template ID
- `user_id` (string) - User identifier

**Response (200 OK):**
```json
{
  "message": "Template applied successfully",
  "meeting_id": "meeting_123",
  "ai_extraction": {
    "summary": "New summary based on custom template...",
    "action_items": ["Item 1", "Item 2"],
    "key_decisions": ["Decision 1"]
  }
}
```

**Error Responses:**
- `400`: Missing fields or empty transcript
- `404`: Template not found or transcript not found
- `500`: AI extraction error or database error

**Implementation Notes:**
- Retrieves template from `recall-templates` container
- Retrieves transcript from `recall-transcripts` container
- Calls Azure OpenAI with template prompt + transcript
- Updates transcript record with new AI extraction results

---

## AI Template Management

### 15. Create AI Extraction Template

**Endpoint:** `POST /templates`

**Description:** Creates a custom AI extraction template for processing transcripts.

**Request Body:**
```json
{
  "user_id": "user@example.com",
  "client_id": "OrgID",
  "template_name": "Sales Call Summary",
  "template_description": "Extract key points from sales calls",
  "prompt": "Extract the following from this meeting transcript:\n1. Key discussion points\n2. Action items\n3. Decision made\n4. Next steps",
  "output_format": "json"
}
```

**Required Fields:**
- `user_id` (string) - User identifier
- `client_id` (string) - Organization identifier
- `template_name` (string) - Template name
- `prompt` (string) - AI extraction instructions

**Optional Fields:**
- `template_description` (string) - Template description
- `output_format` (string) - "json" or "text" (default: "json")
- `is_active` (boolean) - Whether template is active (default: true)

**Response (201 Created):**
```json
{
  "message": "Template created successfully",
  "template_id": "template_uuid_123",
  "template": {
    "id": "template_uuid_123",
    "user_id": "user@example.com",
    "client_id": "OrgID",
    "template_name": "Sales Call Summary",
    "template_description": "Extract key points from sales calls",
    "prompt": "Extract the following...",
    "model": "gpt-5-2025-08-07",
    "temperature": 1.0,
    "output_format": "json",
    "is_active": true,
    "created_at": "2025-11-15T12:00:00Z"
  }
}
```

**Error Responses:**
- `400`: Missing required fields
- `500`: Database error

**Implementation Notes:**
- Stores template in `recall-templates` container
- Model is fixed: `gpt-5-2025-08-07` (latest OpenAI model)
- Temperature is fixed: `1.0` (cannot be changed)
- No `max_tokens` parameter - uses model default

---

### 16. List AI Templates

**Endpoint:** `GET /templates`

**Description:** Returns all AI extraction templates for a user.

**Query Parameters:**
- `user_id` (string, required) - User identifier
- `client_id` (string, required) - Organization identifier

**Response (200 OK):**
```json
{
  "templates": [
    {
      "id": "template_uuid_123",
      "user_id": "user@example.com",
      "client_id": "OrgID",
      "template_name": "Sales Call Summary",
      "template_description": "Extract key points from sales calls",
      "prompt": "Extract the following...",
      "model": "gpt-5-2025-08-07",
      "temperature": 1.0,
      "is_active": true,
      "created_at": "2025-11-15T12:00:00Z"
    }
  ],
  "count": 5
}
```

**Error Responses:**
- `400`: Missing user_id or client_id
- `500`: Database error

**Implementation Notes:**
- Queries `recall-templates` container with partition key = `user_id`

---

### 17. Get Single Template

**Endpoint:** `GET /templates/{template_id}`

**Description:** Returns details of a specific AI extraction template.

**Path Parameters:**
- `template_id` (string, required)

**Query Parameters:**
- `user_id` (string, required) - User identifier
- `client_id` (string, required) - Organization identifier

**Response (200 OK):**
```json
{
  "template": {
    "id": "template_uuid_123",
    "user_id": "user@example.com",
    "client_id": "OrgID",
    "template_name": "Sales Call Summary",
    "prompt": "Extract the following...",
    "model": "gpt-5-2025-08-07",
    "temperature": 1.0,
    "is_active": true
  }
}
```

**Error Responses:**
- `400`: Missing user_id, client_id, or template_id
- `404`: Template not found
- `500`: Database error

---

### 18. Update Template

**Endpoint:** `PATCH /templates/{template_id}`

**Description:** Updates an existing AI extraction template.

**Path Parameters:**
- `template_id` (string, required)

**Request Body:**
```json
{
  "user_id": "user@example.com",
  "client_id": "OrgID",
  "template_name": "Updated Sales Call Summary",
  "prompt": "Updated prompt...",
  "is_active": false
}
```

**Required Fields:**
- `user_id` (string) - User identifier
- `client_id` (string) - Organization identifier

**Optional Fields (any combination):**
- `template_name` (string)
- `template_description` (string)
- `prompt` (string)
- `output_format` (string)
- `is_active` (boolean)

**Response (200 OK):**
```json
{
  "message": "Template updated successfully",
  "template": {
    "id": "template_uuid_123",
    "user_id": "user@example.com",
    "template_name": "Updated Sales Call Summary",
    "model": "gpt-5-2025-08-07",
    "temperature": 1.0,
    "updated_at": "2025-11-15T14:30:00Z"
  }
}
```

**Error Responses:**
- `400`: Missing user_id or client_id
- `404`: Template not found or access denied
- `500`: Database error

**Implementation Notes:**
- Model and temperature remain fixed (gpt-5-2025-08-07, temperature 1.0)
- Old `max_tokens` field is removed if present

---

### 19. Delete Template

**Endpoint:** `DELETE /templates/{template_id}`

**Description:** Deletes an AI extraction template.

**Path Parameters:**
- `template_id` (string, required)

**Query Parameters:**
- `user_id` (string, required) - User identifier
- `client_id` (string, required) - Organization identifier

**Response (200 OK):**
```json
{
  "message": "Template deleted successfully",
  "template_id": "template_uuid_123"
}
```

**Error Responses:**
- `400`: Missing user_id or client_id
- `404`: Template not found or access denied
- `500`: Database error

---

## Webhook Handler

### 20. Recall.ai Webhook Handler

**Endpoint:** `POST /webhook`

**Description:** Receives and processes webhooks from Recall.ai (via Svix) for various lifecycle events.

**Security:** All webhooks are verified using Svix signature verification before processing.

**Supported Event Types:**

#### Bot Lifecycle Events:
- `bot.done` - Bot finished, recording ready
- `bot.fatal` - Bot failed to join meeting
- `bot.recording_permission_denied` - Host denied recording
- `bot.in_call_recording` - Bot is actively recording
- `bot.in_waiting_room` - Bot waiting for host admission

#### Transcript Events:
- `transcript.done` - Transcript generation completed
- `transcript.failed` - Transcript generation failed

#### Calendar Events:
- `calendar.sync_events` - Calendar events updated (triggers incremental sync)
- `calendar.update` - Calendar status changed

#### Slack Events:
- `slack_team.invited` - Bot invited to Slack workspace
- `slack_team.access_revoked` - Bot removed from workspace

**Request Headers (Svix Signature Verification):**
- `svix-id` (string, required) - Webhook ID
- `svix-timestamp` (string, required) - Timestamp
- `svix-signature` (string, required) - HMAC signature

**Request Body (Example - bot.done):**
```json
{
  "event": "bot.done",
  "data": {
    "bot": {
      "id": "bot_abc123",
      "metadata": {}
    },
    "data": {
      "code": "done",
      "sub_code": null,
      "updated_at": "2025-11-15T11:30:12Z"
    }
  }
}
```

**Response (200 OK):**
```
OK
```

**Response (401 Unauthorized):**
```
Invalid webhook signature
```

**Processing Flow for bot.done:**
1. Verify Svix signature (returns 401 if invalid)
2. Retrieve bot details from Recall.ai: `GET /api/v1/bot/{bot_id}`
3. Find associated meeting in `recall-meetings` container
4. Fetch transcript: `GET /api/v1/bot/{bot_id}/transcript`
5. Store transcript in `recall-transcripts` container
6. Extract participants and word count
7. Retrieve user's active AI templates from `recall-templates`
8. Apply AI extraction (custom template or default summary)
9. Update transcript with AI results
10. Update meeting status to "completed"
11. Log event to `recall-logs` container

**Processing Flow for bot.fatal:**
1. Update meeting status to "failed"
2. Store error_code and error_message
3. Log event

**Processing Flow for calendar.sync_events:**
1. Find user by calendar_id
2. Trigger incremental sync using sync logic from timer
3. Fetch events from Recall V2 API
4. Update `recall-meetings` container

**Processing Flow for slack_team.invited:**
1. Call Recall.ai: `PATCH /api/v2/slack-teams/{id}` to activate bot
2. Set bot_name to "WebuildYourAI -- AI Transcription"

**Processing Flow for slack_team.access_revoked:**
1. Call Recall.ai: `DELETE /api/v2/slack-teams/{id}`

**Implementation Notes:**
- Uses `svix` Python library for signature verification
- Webhook secret stored in Key Vault: `RECALL-WEBHOOK-SECRET`
- All webhook events are logged to `recall-logs` container with correlation IDs
- Handles gracefully: if processing fails, returns 500 but doesn't crash

---

## Background Processes

### Timer Trigger 1: Sync Calendar Events

**Function:** `recall_sync_calendar_events`  
**Schedule:** Every 30 minutes  
**Description:** Syncs calendar events from Recall.ai V2 API to local Cosmos DB for faster bot scheduling.

**Process Flow:**
1. Query `recall-users` for all calendar records with `calendar_connected = true`
2. For each connected calendar:
   - Fetch events: `GET /api/v2/calendar-events/?calendar_id={id}`
   - Store complete event structure in `recall-meetings` container
   - Events with meeting URLs are marked with `bot_scheduled: false` for scheduler
   - Preserve existing bot scheduling info if already scheduled
3. Update sync statistics (calendars_processed, events_synced, errors)
4. Log results to `recall-logs` container

**Key Benefits:**
- Reduces real-time API calls to Recall.ai
- Enables fast queries for upcoming meetings
- Provides local data for bot scheduler

**Implementation Notes:**
- Uses V2 API exclusively for calendar events
- Supports multi-calendar: syncs both Google and Microsoft calendars
- Idempotent: can be run multiple times safely
- Handles deleted events via `is_deleted` flag

---

### Timer Trigger 2: Schedule Upcoming Bots

**Function:** `recall_schedule_upcoming_bots`  
**Schedule:** Every 5 minutes  
**Description:** Automatically schedules Recall.ai bots for meetings that need transcription.

**Process Flow:**
1. Query `recall-meetings` for events where:
   - `bot_scheduled = false`
   - `meeting_url` exists
   - `scheduled_start` is within next 24 hours
   - `is_deleted = false`
2. For each unscheduled meeting:
   - Build bot configuration with deduplication_key: `{user_id}_{event_id}`
   - Schedule bot: `POST /api/v2/calendar-events/{event_id}/bot/`
   - Extract bot_id from response
   - Update meeting with `bot_scheduled: true`, bot_id, and recall_bots array
3. Update statistics (meetings_processed, bots_scheduled, errors)
4. Log results to `recall-logs` container

**Key Benefits:**
- Ensures bots join meetings automatically without manual intervention
- 24-hour scheduling window gives Recall.ai ample time for guaranteed joins
- Deduplication prevents creating multiple bots for same event

**Implementation Notes:**
- Uses V2 Calendar Events API for scheduling: `/api/v2/calendar-events/{id}/bot/`
- Bot configuration includes automatic_leave settings (600 second timeouts)
- Handles errors gracefully: marks meeting as "failed" if scheduling fails
- Runs frequently (every 5 minutes) to catch newly synced events quickly

---

## Database Schema

### Cosmos DB Containers

**Container: `recall-meetings`**  
Partition Key: `/meeting_id`

**Purpose:** Stores meeting metadata, bot associations, and calendar event data.

**Document Structure:**
```json
{
  "id": "meeting_123",
  "meeting_id": "meeting_123",
  "user_id": "user@example.com",
  "client_id": "default",
  "bot_id": "bot_abc123",
  "calendar_event_id": "event_abc123",
  "calendar_id": "cal_xyz789",
  "meeting_url": "https://meet.google.com/xxx-yyyy-zzz",
  "meeting_platform": "google_meet",
  "scheduled_start": "2025-11-15T10:00:00Z",
  "scheduled_end": "2025-11-15T11:00:00Z",
  "actual_start": "2025-11-15T10:01:30Z",
  "actual_end": "2025-11-15T10:58:20Z",
  "platform": "google_calendar",
  "platform_id": "platform_event_123",
  "ical_uid": "unique_ical_id",
  "is_deleted": false,
  "status": "completed",
  "bot_scheduled": true,
  "bot_status": "done",
  "recall_bots": [
    {
      "bot_id": "bot_abc123",
      "start_time": "2025-11-15T09:58:00Z",
      "deduplication_key": "user@example.com_event_abc123",
      "meeting_url": "https://meet.google.com/xxx-yyyy-zzz"
    }
  ],
  "created_at": "2025-11-14T15:30:00Z",
  "updated_at": "2025-11-15T11:00:00Z",
  "synced_at": "2025-11-15T09:45:00Z"
}
```

---

**Container: `recall-transcripts`**  
Partition Key: `/meeting_id`

**Purpose:** Stores transcript data and AI extraction results.

**Document Structure:**
```json
{
  "id": "transcript_meeting_123",
  "meeting_id": "meeting_123",
  "bot_id": "bot_abc123",
  "user_id": "user@example.com",
  "client_id": "default",
  "transcript_data": [
    {
      "speaker": "Alice",
      "words": [
        {"text": "Hello", "start_timestamp": 2.18, "end_timestamp": 2.54}
      ]
    }
  ],
  "participants": ["Alice", "Bob", "Carol"],
  "duration_seconds": 3540,
  "word_count": 2450,
  "ai_extraction_results": {
    "summary": "Meeting summary...",
    "action_items": ["Item 1", "Item 2"],
    "key_decisions": ["Decision 1"],
    "sentiment": "positive"
  },
  "template_id": "template_uuid_123",
  "template_name": "Sales Call Summary",
  "created_at": "2025-11-15T11:30:15Z",
  "updated_at": "2025-11-15T11:32:00Z"
}
```

---

**Container: `recall-users`**  
Partition Key: `/user_id`

**Purpose:** Stores user records and calendar integration details. Supports multiple calendars per user.

**Document Structure (Calendar Record):**
```json
{
  "id": "google_user@example.com",
  "user_id": "user@example.com",
  "client_id": "default",
  "calendar_id": "cal_abc123",
  "calendar_provider": "google_calendar",
  "calendar_connected": true,
  "calendar_connected_at": "2025-01-15T10:30:00Z",
  "created_at": "2025-01-15T10:30:00Z",
  "updated_at": "2025-11-04T08:00:00Z"
}
```

**Document Structure (OAuth State - Temporary):**
```json
{
  "id": "oauth_state_uuid-state-token",
  "user_id": "user@example.com",
  "client_id": "default",
  "state": "uuid-state-token",
  "provider": "google_calendar",
  "redirect_uri": "https://recall-uksouth.azurewebsites.net/api/calendar/oauth/callback",
  "created_at": "2025-11-15T10:00:00Z",
  "expires_at": 1731668400.0
}
```

**Notes:**
- Each user can have 2 calendar records: `google_{user_id}` and `microsoft_{user_id}`
- OAuth credentials (refresh_token, client_secret) stored but not returned to clients
- OAuth state documents expire after 10 minutes

---

**Container: `recall-templates`**  
Partition Key: `/user_id`

**Purpose:** Stores AI extraction templates per user.

**Document Structure:**
```json
{
  "id": "template_uuid_123",
  "user_id": "user@example.com",
  "client_id": "default",
  "template_name": "Sales Call Summary",
  "template_description": "Extract key points from sales calls",
  "prompt": "Extract the following from this meeting transcript:\n1. Key discussion points\n2. Action items\n3. Decision made\n4. Next steps",
  "model": "gpt-5-2025-08-07",
  "temperature": 1.0,
  "output_format": "json",
  "is_active": true,
  "created_at": "2025-11-15T12:00:00Z",
  "updated_at": "2025-11-15T14:30:00Z"
}
```

---

**Container: `recall-logs`**  
Partition Key: `/correlation_id`

**Purpose:** Stores structured logs for observability and debugging.

**Document Structure:**
```json
{
  "id": "correlation_id_event_type_timestamp",
  "correlation_id": "meeting_123",
  "event_type": "transcript_processed",
  "timestamp": "2025-11-15T11:30:15.123456Z",
  "bot_id": "bot_abc123",
  "user_id": "user@example.com",
  "word_count": 2450
}
```

---

## Integration Workflows

### Workflow 1: Manual Meeting Transcription

**User Action:** User provides meeting URL in frontend and clicks "Start Transcription"

**Backend Flow:**
1. Frontend calls: `POST /bot` with meeting_url and join_at (optional)
2. Function creates bot via Recall.ai: `POST /api/v1/bot`
3. Function stores meeting record in `recall-meetings`
4. Returns bot_id and meeting_id to frontend

**Bot Lifecycle:**
1. Recall.ai bot joins meeting at scheduled time or immediately
2. Bot records meeting audio/video
3. Meeting ends, bot leaves automatically
4. Recall.ai processes recording and generates transcript

**Webhook Processing:**
1. Recall.ai sends webhook: `bot.done` to `/webhook`
2. Function verifies Svix signature
3. Function fetches transcript: `GET /api/v1/bot/{bot_id}/transcript`
4. Function stores transcript in `recall-transcripts`
5. Function applies AI extraction (custom template or default)
6. Function updates meeting status to "completed"

**Frontend Retrieval:**
1. Frontend polls: `GET /meetings/{meeting_id}` or `GET /transcript/{meeting_id}`
2. Returns meeting details + transcript + AI extraction results

---

### Workflow 2: Automatic Calendar Integration

**User Action:** User clicks "Connect Calendar" in frontend

**OAuth Flow:**
1. Frontend calls: `POST /calendar/oauth/init` with provider (google_calendar or microsoft_outlook)
2. Function generates OAuth URL and stores state in Cosmos DB
3. Frontend redirects user's browser to OAuth URL
4. User authenticates with Google/Microsoft and grants permissions
5. Provider redirects to: `GET /calendar/oauth/callback?code=xxx&state=xxx`
6. Function verifies state, exchanges code for refresh_token
7. Function creates Recall calendar: `POST /api/v2/calendars/`
8. Function stores calendar record (e.g., `google_user@example.com`) in Cosmos DB
9. Function triggers immediate calendar sync
10. Function redirects user to frontend with success message

**Automatic Sync (Background):**
1. Timer trigger runs every 30 minutes: `recall_sync_calendar_events`
2. Fetches events for all connected calendars: `GET /api/v2/calendar-events/?calendar_id={id}`
3. Stores events in `recall-meetings` with `bot_scheduled: false`

**Automatic Scheduling (Background):**
1. Timer trigger runs every 5 minutes: `recall_schedule_upcoming_bots`
2. Queries meetings where `bot_scheduled = false` and starts within 24 hours
3. For each meeting, calls: `POST /api/v2/calendar-events/{event_id}/bot/`
4. Updates meeting with `bot_scheduled: true` and bot details

**Meeting Happens:**
1. Recall.ai bot joins meeting automatically (managed by Recall)
2. Bot records and generates transcript
3. Webhook `bot.done` triggers transcript processing (same as Workflow 1)

---

### Workflow 3: Custom AI Template Application

**User Action:** User creates custom extraction template in frontend

**Template Creation:**
1. Frontend calls: `POST /templates` with template_name, prompt, etc.
2. Function stores template in `recall-templates` with fixed model (gpt-5-2025-08-07)
3. Returns template_id

**Automatic Application (New Meetings):**
1. When `bot.done` webhook received, function checks for user's active templates
2. If active template exists, applies it instead of default summary
3. Stores AI extraction results in transcript

**Manual Reprocessing (Existing Meetings):**
1. Frontend calls: `POST /transcript/{meeting_id}/apply-template` with template_id
2. Function retrieves existing transcript from `recall-transcripts`
3. Function retrieves template from `recall-templates`
4. Function calls Azure OpenAI with template prompt + transcript
5. Function updates transcript with new AI extraction results
6. Returns new extraction to frontend

---

## Error Handling

All endpoints follow consistent error response format:

```json
{
  "error": "Error message description",
  "error_code": "ERROR_CODE"
}
```

**Common Error Codes:**
- `CALENDAR_NOT_CONNECTED` - User's calendar is not connected
- `USER_NOT_FOUND` - User record not found in database
- `TEMPLATE_NOT_FOUND` - AI template not found
- `TRANSCRIPT_NOT_FOUND` - Transcript not available yet
- `TRANSCRIPT_EMPTY` - Transcript data is empty
- `INVALID_PROVIDER` - Calendar provider must be google_calendar or microsoft_outlook

**Common HTTP Status Codes:**
- `200` - Success
- `201` - Resource created
- `400` - Bad request (missing/invalid parameters)
- `401` - Unauthorized (webhook signature verification failed)
- `403` - Forbidden (access denied, user doesn't own resource)
- `404` - Resource not found
- `500` - Internal server error

---

## Rate Limits & Best Practices

**Recall.ai API Limits:**
- Rate limits apply per account tier (check Recall.ai dashboard)
- Implement exponential backoff for 429 responses
- Use webhooks instead of polling for transcript availability

**Azure Functions:**
- Consumption plan: automatic scaling
- Consider Premium plan for production for better performance

**Cosmos DB:**
- Provision adequate RU/s per container
- Use partition keys efficiently (user_id, meeting_id)
- Monitor RU consumption in Azure Portal

**Recommendations:**
- Cache calendar events locally (already implemented via sync timer)
- Use correlation IDs for tracing requests across services
- Monitor webhook processing times
- Set up alerts for failed bot scheduling

---

## Security Considerations

1. **API Authentication:** JWT tokens or API Management subscription keys
2. **User Authorization:** Always verify `user_id` and `client_id` match request owner
3. **Webhook Security:** Svix signature verification (already implemented)
4. **Secrets Management:** All API keys stored in Azure Key Vault
5. **Managed Identity:** Function App uses Managed Identity to access Key Vault (no credentials in code)
6. **OAuth Security:** State tokens expire after 10 minutes, stored securely in Cosmos DB
7. **Multi-Tenancy:** client_id isolation ensures organization data separation

---

## Monitoring & Logging

**Structured Logging:**
- All functions use `shared.utils.log_structured()` for consistent JSON logs
- Correlation IDs trace requests across multiple function calls
- Event types enable filtering and analytics

**Log Storage:**
- Azure Application Insights (real-time monitoring, alerts)
- Cosmos DB `recall-logs` container (long-term storage, queries)

**Key Metrics to Monitor:**
- Bot creation/deletion success rates
- Webhook processing latency
- Calendar sync duration and success rates
- AI extraction success rates
- Cosmos DB RU consumption
- Function execution times

---

## Version History

**v1.0** (2025-11-05):
- Initial implementation with all 20 HTTP endpoints
- Multi-tenancy support (client_id)
- Multi-calendar support (Google + Microsoft simultaneous)
- Enterprise OAuth with multi-tenant apps
- Timer triggers for calendar sync and bot scheduling
- Svix webhook signature verification
- Azure OpenAI integration with gpt-5-2025-08-07
- Comprehensive logging and monitoring

---

## Support & Resources

- **Recall.ai Documentation:** https://docs.recall.ai/
- **Recall.ai V1 API:** https://docs.recall.ai/docs/quickstart
- **Recall.ai V2 Calendar API:** https://docs.recall.ai/docs/calendar-v2-integration-guide
- **Azure Functions:** https://learn.microsoft.com/azure/azure-functions/
- **Cosmos DB:** https://learn.microsoft.com/azure/cosmos-db/
- **Svix Webhooks:** https://docs.svix.com/
- **Azure OpenAI:** https://learn.microsoft.com/azure/ai-services/openai/

---

**End of API Documentation**
