# API Quick Reference - Phase 2 Endpoints

**Base URL:** `https://sandbox-recall-uksouth.azurewebsites.net/api`

## 📋 Pre-Meeting Questionnaire System

### Create Questionnaire
```http
POST /prep/questionnaire/{meeting_id}
Content-Type: application/json
x-functions-key: YOUR_KEY

{
  "user_id": "organizer@example.com",
  "questions": [
    {
      "question_id": "q1",
      "question_text": "What are your priorities?",
      "question_type": "text"
    }
  ]
}
```

**Response:**
```json
{
  "success": true,
  "message": "Questionnaire created and emails sent",
  "questionnaire_url": "https://app.webuildyourai.ai/prep/questionnaire/{meeting_id}",
  "emails_sent": 5
}
```

---

### Submit Response
```http
POST /prep/questionnaire/{meeting_id}/respond
Content-Type: application/json

{
  "participant_email": "participant@example.com",
  "responses": {
    "q1": "My answer here",
    "q2": "Another answer"
  }
}
```

**Response:**
```json
{
  "success": true,
  "message": "Response submitted successfully",
  "aggregated_brief": "AI-generated brief (if 50%+ responses)"
}
```

---

### Get Questionnaire
```http
GET /prep/questionnaire/{meeting_id}?user_id=user@example.com
x-functions-key: YOUR_KEY
```

**Response:**
```json
{
  "success": true,
  "questionnaire": {
    "questions": [...],
    "responses": [...],
    "aggregated_brief": "AI summary",
    "response_rate": "60%"
  }
}
```

---

## 📊 Meeting Briefing Pack System

### Get Briefing Pack
```http
GET /prep/briefing/{meeting_id}?user_id=user@example.com
x-functions-key: YOUR_KEY
```

**Response:**
```json
{
  "success": true,
  "briefing_pack": {
    "previous_meetings": [
      {
        "meeting_id": "...",
        "meeting_title": "...",
        "scheduled_start": "...",
        "key_points": ["...", "..."]
      }
    ],
    "open_action_items": [
      {
        "item": "Complete Q4 budget review",
        "assigned_to": "alice@example.com",
        "from_meeting": "..."
      }
    ],
    "pending_decisions": [
      {
        "decision": "Approve vendor selection",
        "context": "...",
        "mentioned_in": "..."
      }
    ],
    "suggested_agenda": [
      "Review open action items",
      "Discuss Q1 planning",
      "...more items..."
    ],
    "smart_scheduling_analysis": {
      "scheduled_time": "2026-02-05T14:00:00Z",
      "optimal_time": true,
      "warnings": [
        "⚠️ Back-to-back meetings detected"
      ],
      "recommendations": [
        "✓ Optimal meeting time (mid-afternoon)",
        "💡 This group typically meets around 15:00"
      ],
      "fatigue_risk": false,
      "conflicts_detected": 0
    }
  }
}
```

---

### AI Agenda Suggestions
```http
POST /prep/agenda-suggest
Content-Type: application/json
x-functions-key: YOUR_KEY

{
  "meeting_id": "meeting_123",
  "user_id": "organizer@example.com",
  "meeting_title": "Q1 Planning Review",
  "participants": ["alice@example.com", "bob@example.com"],
  "scheduled_start": "2026-02-05T14:00:00Z"
}
```

**Response:**
```json
{
  "success": true,
  "suggested_agenda": [
    "1. Review Q4 outcomes and lessons learned",
    "2. Discuss Q1 priorities and goals",
    "3. Address open action items from previous meetings",
    "4. Budget allocation for Q1 initiatives",
    "5. Team capacity planning"
  ],
  "context_used": {
    "previous_meetings_analyzed": 3,
    "action_items_found": 5,
    "decisions_pending": 2
  }
}
```

---

## ⏰ Timer Function (Automatic)

### Send Briefing Packs
**Trigger:** Runs automatically daily at **10:00 AM UTC**

**What it does:**
- Finds all meetings scheduled 24-30 hours in the future
- Generates briefing pack for each meeting
- Sends email to meeting organizer with:
  - Historical context (previous meetings)
  - Open action items
  - Pending decisions
  - AI-generated agenda suggestions
  - Smart scheduling analysis

**Manual Testing:**
Navigate to Azure Portal → Function App → recall_send_briefing_packs → "Test/Run"

---

## 🔑 Authentication

### Get Function Keys
```bash
# Master key (works for all functions)
az functionapp keys list \
  --name sandbox-recall-uksouth \
  --resource-group sandbox

# Function-specific key
az functionapp function keys list \
  --name sandbox-recall-uksouth \
  --resource-group sandbox \
  --function-name recall_create_questionnaire
```

---

## 📝 Smart Scheduling Analysis Details

The briefing pack includes comprehensive scheduling analysis:

### 1. Timezone Considerations
- Participant timezone distribution
- Optimal time recommendations for global teams
- Early/late meeting warnings

### 2. Workload Analysis
- Meeting density per day
- Overload detection (4+ meetings/day)
- Context switching recommendations

### 3. Fatigue Detection
- Back-to-back meeting identification
- 3+ meetings within 2-hour window warnings
- Buffer time recommendations

### 4. Conflict Detection
- Overlapping meeting detection (±30 min window)
- Scheduling conflict warnings
- Cross-reference with existing meetings

### 5. Historical Patterns
- 90-day meeting history analysis
- Typical meeting times for participant groups
- Frequency pattern identification
- Personalized recommendations

---

## 🧪 Testing Examples

### Test Complete Questionnaire Flow
```bash
# 1. Create questionnaire
curl -X POST "https://sandbox-recall-uksouth.azurewebsites.net/api/prep/questionnaire/test_001" \
  -H "Content-Type: application/json" \
  -H "x-functions-key: YOUR_KEY" \
  -d '{"user_id": "owner@example.com", "questions": [{"question_id": "q1", "question_text": "What are your priorities?", "question_type": "text"}]}'

# 2. Submit response (participant 1)
curl -X POST "https://sandbox-recall-uksouth.azurewebsites.net/api/prep/questionnaire/test_001/respond" \
  -H "Content-Type: application/json" \
  -d '{"participant_email": "user1@example.com", "responses": {"q1": "Budget and planning"}}'

# 3. Submit response (participant 2)
curl -X POST "https://sandbox-recall-uksouth.azurewebsites.net/api/prep/questionnaire/test_001/respond" \
  -H "Content-Type: application/json" \
  -d '{"participant_email": "user2@example.com", "responses": {"q1": "Team allocation"}}'

# 4. Get questionnaire (should show AI brief if 50%+ responded)
curl -X GET "https://sandbox-recall-uksouth.azurewebsites.net/api/prep/questionnaire/test_001?user_id=owner@example.com" \
  -H "x-functions-key: YOUR_KEY"
```

---

## 🐛 Troubleshooting

### Check Function Logs
```bash
az webapp log tail --name sandbox-recall-uksouth --resource-group sandbox
```

### Verify Function Status
```bash
az functionapp function show \
  --name sandbox-recall-uksouth \
  --resource-group sandbox \
  --function-name recall_create_questionnaire
```

### Test Function Locally
```bash
func start
curl -X POST "http://localhost:7071/api/prep/questionnaire/test_001" ...
```

---

## 📚 Related Documentation

- [PHASE_2_COMPLETION.md](./PHASE_2_COMPLETION.md) - Full implementation details
- [PHASE_2_DEPLOYMENT.md](./PHASE_2_DEPLOYMENT.md) - Deployment guide
- [shared/models.py](./shared/models.py) - Data models
- [shared/email_service.py](./shared/email_service.py) - Email templates

---

**Last Updated:** 2026-02-02
**Environment:** sandbox-recall-uksouth
**Status:** ✅ All endpoints operational
