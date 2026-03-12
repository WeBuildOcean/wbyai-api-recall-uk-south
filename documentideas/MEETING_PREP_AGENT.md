# Meeting Preparation Agent - Feature Documentation

## Overview

The Meeting Preparation Agent enhances meeting productivity by providing AI-powered pre-meeting briefings and automated post-meeting summaries. The system leverages historical meeting data, action item tracking, and OpenAI to deliver personalized, contextual insights to all meeting participants.

## Features

### 1. Pre-Meeting Briefing Packs 📋

Automatically sent 24 hours before scheduled meetings via email.

**Contents:**
- **Previous Meetings**: Historical context from similar meetings with same participants
- **Open Action Items**: Outstanding tasks assigned in previous meetings
- **Pending Decisions**: Unresolved decisions requiring attention
- **AI-Generated Agenda**: Smart agenda suggestions based on context
- **Smart Scheduling**: Time optimization recommendations

**Delivery Method:**
- Email sent via Azure Communication Services
- HTML formatted with professional styling
- Mobile-responsive design

### 2. Post-Meeting Summary Emails ✉️

Sent automatically after AI extraction completes.

**Contents:**
- **Meeting Summary**: AI-generated executive summary
- **Key Points**: Important discussion highlights
- **Action Items**: Personalized per participant (optional)
- **Decisions Made**: Key decisions and outcomes
- **Recommendations**: AI-suggested next steps

**Personalization:**
- Action items filtered by assignee
- Name-based matching (email or display name)
- User-configurable via settings

### 3. AI-Powered Agenda Generation 🤖

On-demand agenda suggestion API using historical data.

**Data Sources:**
- Previous meetings with overlapping participants
- Open action items from past meetings
- Pending decisions requiring follow-up
- Meeting context (title, description)

**AI Model:**
- OpenAI GPT-4o-mini for cost efficiency
- Fallback to generic agenda if API fails
- Context-aware suggestions

### 4. Historical Meeting Analysis 📊

Smart historical context retrieval.

**Participant Overlap Algorithm:**
- Finds meetings with ≥2 overlapping participants
- Sorts by participant overlap count
- Excludes current meeting
- Limits to 5 most recent relevant meetings

**Status Filtering:**
- Only completed meetings
- Excludes deleted/failed meetings
- Time-sorted (most recent first)

### 5. Smart Scheduling Recommendations ⏰

Time optimization based on historical patterns.

**Analysis:**
- Typical meeting time for participant group
- Average meeting duration
- Meeting frequency patterns
- Recommendations for optimal scheduling

---

## Architecture

### Components

```
Meeting Prep Agent
├── shared/
│   ├── email_service.py           # Azure Communication Services integration
│   ├── email_helpers.py            # Post-meeting email orchestration
│   ├── meeting_prep_service.py    # Briefing pack generation
│   └── models.py                  # Pydantic data models
├── recall_send_briefing_packs/    # Timer function (daily 10 AM UTC)
├── recall_get_briefing_pack/      # HTTP GET endpoint
└── recall_suggest_agenda/         # HTTP POST endpoint
```

### Data Flow

#### Pre-Meeting Briefing Flow
```
1. Timer Trigger (daily 10 AM UTC)
   ↓
2. Query meetings 24-30 hours in future
   ↓
3. Check user settings (meeting_prep.enabled)
   ↓
4. Generate briefing pack:
   - Find similar meetings
   - Aggregate open action items
   - Extract pending decisions
   - Generate AI agenda
   - Analyze scheduling patterns
   ↓
5. Send email via Azure Communication Services
   ↓
6. Track delivery in Cosmos DB (recall-email-delivery)
```

#### Post-Meeting Email Flow
```
1. AI Extraction completes (recall_process_ai_extraction)
   ↓
2. Check user settings (post_meeting_emails.enabled)
   ↓
3. For each participant:
   - Retrieve user settings
   - Personalize action items (optional)
   - Send email via Azure Communication Services
   - Track delivery status
   ↓
4. Log delivery in Cosmos DB
```

---

## Database Schema

### recall-meeting-prep Container

**Partition Key:** `/meeting_id`

```json
{
  "id": "prep_{meeting_id}",
  "meeting_id": "meeting_xxx",
  "user_id": "guid",
  "client_id": "org-id",
  "scheduled_start": "2026-02-03T14:00:00Z",
  "participants": ["user1@example.com", "user2@example.com"],
  "briefing_pack": {
    "previous_meetings": [...],
    "open_action_items": [...],
    "pending_decisions": [...],
    "suggested_agenda": [...],
    "smart_scheduling_suggestions": {...}
  },
  "questionnaire": null,
  "created_at": "2026-02-02T14:00:00Z",
  "updated_at": "2026-02-02T14:00:00Z"
}
```

### recall-email-delivery Container

**Partition Key:** `/meeting_id`

```json
{
  "id": "briefing_{meeting_id}",
  "meeting_id": "meeting_xxx",
  "email_type": "briefing_pack",
  "recipient_email": "user@example.com",
  "recipient_name": "John Doe",
  "sent_at": "2026-02-02T14:00:00Z",
  "status": "delivered",
  "error_message": null,
  "retry_count": 0
}
```

---

## User Settings

### meeting_prep Settings

```json
{
  "meeting_prep": {
    "enabled": true,
    "briefing_timing_hours": 24,
    "email_notifications": true,
    "include_historical_context": true,
    "auto_generate_agenda": true
  }
}
```

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `enabled` | boolean | `true` | Enable/disable meeting prep feature |
| `briefing_timing_hours` | number | `24` | Hours before meeting to send briefing |
| `email_notifications` | boolean | `true` | Send email notifications |
| `include_historical_context` | boolean | `true` | Include previous meetings in briefing |
| `auto_generate_agenda` | boolean | `true` | Generate AI agenda suggestions |

### post_meeting_emails Settings

```json
{
  "post_meeting_emails": {
    "enabled": true,
    "send_to_all_participants": true,
    "personalize_action_items": true
  }
}
```

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `enabled` | boolean | `true` | Enable/disable post-meeting emails |
| `send_to_all_participants` | boolean | `true` | Send to all participants or owner only |
| `personalize_action_items` | boolean | `true` | Filter action items per participant |

---

## API Endpoints

### GET /recall/prep/briefing-pack/{meeting_id}

Retrieve pre-meeting briefing pack.

**Authorization:** Owner or participant only

**Query Parameters:**
- `user_id` (required): User GUID

**Response Codes:**
- `200`: Success
- `400`: Missing user_id parameter
- `403`: Unauthorized (not owner/participant)
- `404`: Briefing pack not found
- `500`: Server error

**Example:**
```bash
curl "https://app.webuildyourai.ai/recall/prep/briefing-pack/meeting_xxx?user_id=guid" \
  -H "x-functions-key: YOUR_FUNCTION_KEY"
```

### POST /recall/prep/agenda-suggest

Generate AI-powered agenda suggestions.

**Request Body:**
```json
{
  "user_id": "guid",
  "participants": ["user1@example.com", "user2@example.com"],
  "meeting_context": {
    "title": "Q1 Planning",
    "description": "Strategic planning session",
    "duration_minutes": 60
  }
}
```

**Response Codes:**
- `200`: Success
- `400`: Invalid request (missing user_id or participants)
- `500`: Server error

**Example:**
```bash
curl -X POST "https://app.webuildyourai.ai/recall/prep/agenda-suggest" \
  -H "Content-Type: application/json" \
  -H "x-functions-key: YOUR_FUNCTION_KEY" \
  -d '{
    "user_id": "guid",
    "participants": ["user1@example.com", "user2@example.com"]
  }'
```

---

## Email Templates

### Briefing Pack Email

**Subject:** `Briefing Pack: {Meeting Title} - {Date}`

**Sections:**
1. **Header**: Meeting details (title, date, time, participants)
2. **Previous Meetings**: Table of historical meetings
3. **Open Action Items**: List of outstanding tasks
4. **Pending Decisions**: Decisions requiring attention
5. **Suggested Agenda**: AI-generated agenda items
6. **Smart Scheduling**: Time recommendations
7. **Footer**: Powered by branding

**Styling:**
- Professional HTML layout
- Mobile-responsive
- Brand colors and fonts
- Clean, scannable format

### Post-Meeting Summary Email

**Subject:** `Meeting Summary: {Meeting Title} - {Date}`

**Sections:**
1. **Personalized Greeting**: "Hi {Name},"
2. **Meeting Summary**: Executive summary paragraph
3. **Key Points**: Bulleted list of highlights
4. **Your Action Items**: Personalized tasks (if enabled)
5. **Decisions Made**: Key outcomes
6. **Recommendations**: Next steps
7. **Footer**: Powered by branding

---

## Timer Function Schedule

### recall_send_briefing_packs

**Schedule:** `0 0 10 * * *` (Daily at 10:00 AM UTC)

**Process:**
1. Calculate time window (24-30 hours from now)
2. Query meetings in window with status='scheduled'
3. For each meeting:
   - Fetch primary user settings
   - Check `meeting_prep.enabled`
   - Check delivery tracking (prevent duplicates)
   - Generate briefing pack
   - Send email
   - Track delivery

**Performance:**
- Parallel processing of meetings
- Timeout: 5 minutes (Azure Functions timeout)
- Retry logic: 3 attempts per email
- Error handling: Continue on individual failures

---

## Azure Communication Services Integration

### Email Service Configuration

**Connection String:** `ACS-CONN` (Key Vault secret)
**Sender Email:** `ACS-EMAIL-SENDER` (Key Vault secret or default)

**Default Sender:**
- Format: `DoNotReply@{resource-name}.azurecomm.net`
- Resource: `outreach-uksouth`
- Default: `DoNotReply@outreach-uksouth.azurecomm.net`

### Email Sending

**Implementation:**
- Async email sending via `begin_send()`
- HTML content with fallback plain text
- Recipient name personalization
- Error handling and logging
- Retry mechanism (3 attempts)

**Tracking:**
- Status: `sent`, `delivered`, `failed`
- Timestamps: `sent_at`, `delivered_at`
- Error messages logged
- Retry count tracked

---

## Error Handling

### Common Error Scenarios

#### 1. Email Service Initialization Failed
**Cause:** Missing ACS-CONN secret
**Resolution:** Verify Key Vault secret exists
**Fallback:** Log error, skip email sending

#### 2. OpenAI API Failure
**Cause:** API timeout or rate limit
**Resolution:** Use generic agenda fallback
**Fallback:** Return predefined agenda items

#### 3. Cosmos DB Query Timeout
**Cause:** Large dataset or partition throttling
**Resolution:** Reduce query scope
**Fallback:** Return empty results

#### 4. Missing User Settings
**Cause:** New user without settings
**Resolution:** Use default settings
**Fallback:** Enabled by default

### Logging

All errors logged with prefix:
- `[EMAIL]` - Email service errors
- `[BRIEFING]` - Briefing generation errors
- `[PREP]` - Meeting prep service errors

**Log Levels:**
- `ERROR`: Critical failures
- `WARNING`: Recoverable issues
- `INFO`: Normal operations

---

## Testing

### Test Suite

**Location:** `tests/`

**Coverage:**
- Unit tests: 46 tests
- Integration tests: 32 tests
- Total: 78 tests

**Test Categories:**
1. Email service initialization
2. Briefing pack generation
3. Post-meeting email sending
4. Action item personalization
5. Historical meeting analysis
6. AI agenda generation
7. Timer function execution
8. API endpoint validation

**Run Tests:**
```bash
# All tests
pytest

# Unit tests only
pytest tests/unit/

# With coverage
pytest --cov --cov-report=html
```

**See:** `TESTING.md` for detailed test documentation

---

## Monitoring & Analytics

### Key Metrics

**Email Delivery:**
- Total briefings sent per day
- Delivery success rate
- Average send time
- Failure reasons

**User Engagement:**
- Briefing pack open rates (tracked separately)
- Settings enabled/disabled counts
- Feature adoption rate

**AI Performance:**
- Agenda generation success rate
- OpenAI API latency
- Fallback usage frequency

### Application Insights Queries

**Failed Email Deliveries:**
```kusto
traces
| where message contains "[EMAIL]" and severityLevel >= 3
| where timestamp > ago(24h)
| summarize count() by resultCode
```

**Briefing Pack Generation Time:**
```kusto
dependencies
| where name contains "MeetingPrepService"
| summarize avg(duration), max(duration) by bin(timestamp, 1h)
```

---

## Deployment

### Azure Resources Required

1. **Azure Communication Services**
   - Resource: `outreach-uksouth`
   - Email domain configured
   - Connection string in Key Vault

2. **Cosmos DB Containers**
   - `recall-meeting-prep` (serverless)
   - `recall-email-delivery` (serverless)

3. **Key Vault Secrets**
   - `ACS-CONN`
   - `ACS-EMAIL-SENDER` (optional)

### Deployment Commands

**Sandbox:**
```bash
func azure functionapp publish sandbox-recall-uksouth
```

**Production:**
```bash
func azure functionapp publish api-recall-uksouth
```

### Post-Deployment Verification

1. Check Function App logs for errors
2. Verify timer function is enabled
3. Test API endpoints
4. Confirm email sending works
5. Check Cosmos DB containers created

---

## Troubleshooting

### Briefing Packs Not Sending

**Check:**
1. Timer function enabled in Function App
2. User settings `meeting_prep.enabled = true`
3. Meeting status is `scheduled`
4. Meeting scheduled 24-30 hours in future
5. ACS connection string valid
6. No delivery tracking record exists (duplicate prevention)

**Logs:**
```bash
# Azure CLI
az functionapp logs tail --name sandbox-recall-uksouth --resource-group webuildyourai-rg
```

### Post-Meeting Emails Not Sending

**Check:**
1. AI extraction completed successfully
2. User settings `post_meeting_emails.enabled = true`
3. Participants array populated
4. Email summary generated by AI
5. ACS connection string valid

### Action Items Not Personalized

**Check:**
1. User settings `personalize_action_items = true`
2. Action items have `assignee` field
3. Assignee matches participant email or name
4. Case-insensitive matching enabled

---

## Future Enhancements

### Phase 2 (Pending)

1. **Pre-Meeting Questionnaires** (Task #5)
   - Custom questions per meeting type
   - Response collection before meeting
   - Summary in briefing pack

2. **Advanced Smart Scheduling** (Task #9)
   - Participant timezone analysis
   - Optimal meeting times per group
   - Conflict detection
   - Workload balancing

3. **Meeting Insights Dashboard**
   - Visualization of action item completion rates
   - Meeting effectiveness scores
   - Participant engagement metrics

4. **PDF Briefing Packs**
   - Generate PDF attachments
   - Offline access
   - Professional formatting

5. **Calendar Integration**
   - Add briefing pack link to calendar event
   - Meeting reminders with context
   - Automatic bot scheduling

---

## Support & Documentation

**Primary Documentation:**
- `README.md` - API reference
- `TESTING.md` - Test suite documentation
- `MEETING_PREP_AGENT.md` (this file) - Feature documentation

**Setup Guides:**
- `scripts/manual-setup-instructions.md` - Manual Azure setup
- `scripts/setup-azure-acs.ps1` - Automated setup script

**Additional Resources:**
- Azure Communication Services docs
- OpenAI API documentation
- Cosmos DB best practices

**Support Contact:**
- Check Function App logs first
- Review Cosmos DB data
- Verify Key Vault secrets
- Test email sending manually

---

## Change Log

### Version 1.0 (2026-02-02)
- ✅ Pre-meeting briefing packs
- ✅ Post-meeting summary emails
- ✅ AI-powered agenda generation
- ✅ Historical meeting analysis
- ✅ Smart scheduling recommendations
- ✅ Personalized action item filtering
- ✅ Azure Communication Services integration
- ✅ Timer-based scheduling
- ✅ API endpoints for briefing retrieval
- ✅ Comprehensive test suite (78 tests)

---

**Last Updated:** 2026-02-02
**Version:** 1.0
**Status:** Production Ready (Deployed to Sandbox)
