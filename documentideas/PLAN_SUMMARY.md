# Implementation Plan Summary

## 📋 Overview

Plan for implementing **Meeting Preparation Agent** and **Post-Meeting Email Automation** for the Recall.ai transcription system.

**Status**: ✅ **APPROVED - Ready to Begin**

---

## ✅ Key Findings from Codebase Analysis

### Already Implemented
1. **Email Summary Writer Agent** - Exists in `agent_builder_workflow.py` (lines 102-163)
   - Generates structured email summaries with subject, summary, decisions, action items, risks
   - Currently runs but emails not being sent (missing email service integration)

2. **Participant Extraction with Emails** - Fully implemented in `recall_preprocess_transcript`
   - Extracts participant name, email, and role from Recall.ai transcript data
   - Email-based participant matching (handles reconnections)
   - Stored in `semantic_input.participants[]` array
   - **No additional work needed** ✅

3. **Agent Builder Workflow** - Complete pipeline for transcript analysis
   - 7 specialized agents (summary, actions, decisions, risks, sentiment, metadata, recommendations)
   - Tokenization tracking for billing
   - Multi-user joint meeting support

4. **Database Infrastructure** - Cosmos DB containers ready
   - `recall-meetings` - Meeting records
   - `recall-transcripts` - Raw transcripts
   - `recall-preprocessed` - Processed semantic data
   - `recall-extractions` - AI extraction results
   - `recall-settings` - User preferences

### Missing Components (To Build)
1. **Email Service Integration** - Need to implement Azure Communication Services client
2. **Post-Meeting Email Sending** - Hook into extraction completion to send emails
3. **Meeting Prep Container** - New `recall-meeting-prep` Cosmos DB container
4. **Historical Meeting Analysis** - Query and aggregate previous meeting data
5. **Briefing Pack Generation** - AI-powered agenda suggestions
6. **Timer Function** - Scheduled 24-hour advance briefing delivery
7. **Meeting Prep API Endpoints** - REST endpoints for briefing packs and suggestions

---

## 🎯 Confirmed Scope

### MVP Features (4-5 weeks)

#### 1. Post-Meeting Email Automation ✅
- Send automated email summaries to all participants after meeting completes
- Personalized action items filtered by assignee
- Uses existing `email_summary_writer` agent output
- Participant emails extracted from `semantic_input.participants[]`
- Respects user settings (opt-out capability)
- Delivery tracking in Cosmos DB

#### 2. Meeting Preparation Agent ✅
- **24-Hour Advance Briefing Packs** containing:
  - Previous meeting summaries with same participant group
  - Open action items from previous meetings
  - Pending decisions requiring follow-up
  - AI-generated suggested agenda based on patterns

- **Smart Scheduling Recommendations**:
  - Calendar availability analysis
  - Time zone optimization
  - Meeting fatigue detection
  - Preparation time requirements

- **API Endpoints**:
  - `GET /recall/prep/briefing/{meeting_id}` - Fetch briefing pack
  - `POST /recall/prep/agenda-suggest` - Generate agenda suggestions

### Phase 2 Features (Future) 📋
- Pre-meeting questionnaire system
- Advanced calendar optimization analytics
- Participant questionnaire response aggregation

---

## 🏗️ Architecture Decisions

### Email Service
**Provider**: Azure Communication Services (ACS)
- Native Azure integration
- Minimal cost
- Built-in deliverability
- Sender: `meetings@webuildyourai.com`

### Database Schema
**New Container**: `recall-meeting-prep`
- Partition Key: `meeting_id`
- Stores briefing packs, questionnaire data (future)
- Links to existing `recall-meetings` records

**Extended Settings**: `recall-settings` container
```json
{
  "meeting_prep": {
    "enabled": true,
    "briefing_timing_hours": 24,
    "email_notifications": true,
    "auto_generate_agenda": true
  },
  "post_meeting_emails": {
    "enabled": true,
    "send_to_all_participants": true,
    "personalize_action_items": true
  }
}
```

### Timer Trigger
- Schedule: Daily at 10:00 AM UTC (`0 0 10 * * *`)
- Finds meetings in 24-30 hour window
- Generates and sends briefing packs
- Stores delivery status

---

## 📅 Implementation Timeline

| Week | Phase | Key Deliverables |
|------|-------|-----------------|
| **1** | Email Foundation | ACS integration, email templates, schema design |
| **2** | Post-Meeting Emails | Integration in AI extraction, personalized emails |
| **2-3** | Meeting Prep Core | Historical analyzer, briefing generation, timer function |
| **3** | API Endpoints | Briefing pack API, agenda suggestions, smart scheduling |
| **4** | Testing & QA | Unit tests, integration tests, 80%+ coverage |
| **4-5** | Documentation | README updates, migration guide, deployment docs |

---

## 🚀 Next Immediate Actions

### Setup Tasks (Week 1 - Day 1-2)
1. **Azure Communication Services Setup**
   - Create ACS resource in Azure Portal
   - Configure email domain: `meetings@webuildyourai.com`
   - Get connection string
   - Add to Key Vault: `ACS-CONNECTION-STRING`, `ACS-EMAIL-SENDER`

2. **Database Schema**
   - Create `recall-meeting-prep` container in Cosmos DB
   - Partition key: `meeting_id`
   - Update `shared/models.py` with new data models

3. **Email Templates**
   - Design HTML templates for briefing packs
   - Design HTML templates for post-meeting summaries
   - Professional formatting with WebuildYourAI branding

### Development Tasks (Week 1 - Day 3-5)
4. **Email Service Implementation**
   - Create `shared/email_service.py` with ACS client
   - Implement `send_briefing_pack()` method
   - Implement `send_post_meeting_summary()` method
   - Add retry logic and error handling

5. **Post-Meeting Email Integration**
   - Modify `recall_process_ai_extraction/__init__.py`
   - Call email service after extraction completes
   - Implement personalization logic
   - Add delivery tracking

---

## 🔑 Key Integration Points

### Post-Meeting Email Flow
```
recall_webhook (bot.done)
  ↓
recall_preprocess_transcript (extract participants with emails)
  ↓
recall_process_ai_extraction (run Agent Builder workflow)
  ↓ (NEW)
send_post_meeting_emails() [For each participant]
  ↓
Azure Communication Services → Email delivered
  ↓
Update delivery status in recall-extractions
```

### Meeting Prep Flow
```
Timer Trigger (daily 10:00 AM UTC)
  ↓
Query recall-meetings (scheduled_start in 24-30 hours)
  ↓
For each meeting:
  - Find similar historical meetings (by participants)
  - Aggregate open action items
  - Extract pending decisions
  - Generate AI agenda suggestions
  ↓
Create briefing pack in recall-meeting-prep container
  ↓
Send email via Azure Communication Services
  ↓
Store delivery status
```

---

## ⚠️ Critical Considerations

### Email Deliverability
- Configure SPF, DKIM, DMARC records for domain
- Monitor bounce rates and spam reports
- Add unsubscribe links to all emails
- Use transactional email classification

### Performance
- Historical queries use cross-partition queries (optimize with caching)
- Participant email extraction already optimized (email-based matching)
- Timer function may process many meetings (batch processing)

### Privacy & Compliance
- Respect user settings (opt-out for emails)
- Respect anonymisation settings (already implemented)
- Email content should not expose sensitive data inappropriately
- Add email disclaimers about confidentiality

### Testing Strategy
- Mock Azure Communication Services in tests
- Test participant email extraction from preprocessed data
- Integration tests for end-to-end email flow
- Load testing for timer function (many concurrent meetings)

---

## 📊 Success Metrics

### Post-Meeting Emails
- ✅ 95%+ delivery success rate
- ✅ Emails sent within 5 minutes of extraction completion
- ✅ Personalization working (action items filtered correctly)
- ✅ User opt-out respected

### Meeting Prep Agent
- ✅ Briefings sent 24 hours before 90%+ of scheduled meetings
- ✅ Historical analysis finds relevant past meetings
- ✅ Open action items correctly aggregated
- ✅ AI agendas contextually relevant (user feedback)

---

## 📝 Code References

### Files to Modify
- `shared/email_service.py` (CREATE NEW)
- `shared/email_helpers.py` (CREATE NEW)
- `shared/meeting_prep_service.py` (CREATE NEW)
- `shared/models.py` (ADD: MeetingPrepRecord, BriefingPackContent)
- `recall_process_ai_extraction/__init__.py` (MODIFY: Add email sending after line 203)
- `recall_send_briefing_packs/__init__.py` (CREATE NEW - Timer function)

### Existing Code to Leverage
- `shared/agent_builder_workflow.py` - email_summary_writer agent (lines 102-163)
- `recall_preprocess_transcript/__init__.py` - participant extraction (lines 236-378)
- `recall_webhook/__init__.py` - extract_participants function (line 942)
- `shared/utils.py` - get_cosmos_container, get_secret, recall_api_request

---

## 🎓 Developer Notes

### Participant Email Extraction (Already Working!)
The preprocessing pipeline already extracts participant emails from Recall.ai transcript data:

```python
# From recall_preprocess_transcript/__init__.py (lines 252-258)
{
  "participants": [
    {
      "name": "Ocean Crawley",
      "email": "ocean@webuildyourai.com",
      "role": "Organizer"
    }
  ]
}
```

Access in extraction:
```python
semantic_input = preprocessed_doc.get("semantic_input", {})
participants = semantic_input.get("participants", [])

for participant in participants:
    email = participant.get("email")  # Ready to use!
    name = participant.get("name")
    role = participant.get("role")
```

### Email Summary Writer (Already Built!)
The agent builder workflow already has the email_summary_writer agent defined. We just need to:
1. Run it during extraction (add to workflow)
2. Send the output via email service

### Historical Meeting Queries
Use cross-partition queries to find meetings with overlapping participants:

```python
query = f"""
SELECT c.meeting_id, c.scheduled_start, c.meeting_title
FROM c
WHERE c.status = 'completed'
ORDER BY c.scheduled_start DESC
"""
```

Then filter in Python code for participant overlap.

---

## 🔐 Security & Secrets

### Key Vault Secrets to Add
- `ACS-CONNECTION-STRING` - Azure Communication Services connection string
- `ACS-EMAIL-SENDER` - Configured sender email address

### Existing Secrets (Already Available)
- `RECALL-API-KEY` - Recall.ai API access
- `OPENAI-API-KEY` - OpenAI for AI extraction and agenda generation
- `COSMOS-CONN` - Cosmos DB connection string
- `SERVICE-BUS-CONN` - Service Bus for queues

---

## 📚 Documentation Updates Needed

1. **README.md**: Add new API endpoints and features
2. **API Documentation**: Document briefing pack and agenda endpoints
3. **User Guide**: How to enable/disable meeting prep and post-meeting emails
4. **Configuration Guide**: Setting up Azure Communication Services
5. **Migration Guide**: Steps to deploy new features

---

## ✅ Ready to Begin

All questions answered, scope confirmed, architecture decided.

**Start with**: Email Service Foundation (Week 1, Days 1-5)

**Parallel tracks**:
- Email service + templates
- Database schema design
- Post-meeting email integration
- Meeting prep core logic

**End goal**: Both features deployed and tested by end of Week 4.
