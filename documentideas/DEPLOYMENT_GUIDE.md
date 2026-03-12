# 🚀 Deployment Guide - Meeting Prep Agent & Post-Meeting Emails

## Quick Start (3 Steps)

### 1. Azure Setup (10 minutes)

**Option A - PowerShell Script (Recommended)**:
```powershell
cd scripts
.\setup-azure-acs.ps1
```

**Option B - Manual Setup**:
Follow instructions in `scripts/manual-setup-instructions.md`

### 2. Deploy Code (5 minutes)

```bash
# Install dependencies
pip install -r requirements.txt

# Deploy to Azure
func azure functionapp publish api-recall-uksouth

# Or use VS Code Azure Functions extension
```

### 3. Enable Features (2 minutes)

Update user settings in Cosmos DB (`recall-settings` container):

```json
{
  "settings": {
    "meeting_prep": {
      "enabled": true,
      "briefing_timing_hours": 24,
      "email_notifications": true
    },
    "post_meeting_emails": {
      "enabled": true,
      "send_to_all_participants": true,
      "personalize_action_items": true
    }
  }
}
```

**Done! 🎉**

---

## What Gets Deployed

### New Azure Functions

1. **`recall_send_briefing_packs`** (Timer Trigger)
   - Runs daily at 10:00 AM UTC
   - Sends 24-hour advance briefing packs
   - Route: N/A (automated)

2. **`recall_get_briefing_pack`** (HTTP Trigger)
   - Retrieves briefing pack for a meeting
   - Route: `GET /recall/prep/briefing/{meeting_id}?user_id={email}`

3. **`recall_suggest_agenda`** (HTTP Trigger)
   - Generates AI-powered agenda suggestions
   - Route: `POST /recall/prep/agenda-suggest`

### Modified Functions

1. **`recall_process_ai_extraction`**
   - Now sends post-meeting emails after AI extraction
   - Checks user settings for email preferences
   - Personalizes action items per participant

### New Shared Modules

1. **`shared/email_service.py`** - Azure Communication Services integration
2. **`shared/email_helpers.py`** - Post-meeting email logic
3. **`shared/meeting_prep_service.py`** - Briefing pack generation
4. **`shared/agent_builder_workflow.py`** - Updated to run email_summary_writer agent

### New Database Containers

1. **`recall-meeting-prep`** (partition key: `/meeting_id`)
   - Stores briefing packs and preparation data

2. **`recall-email-delivery`** (partition key: `/meeting_id`)
   - Tracks email delivery status

---

## Testing

### Test Post-Meeting Emails

1. **Complete a meeting with the bot**
2. **Wait for AI extraction** (~2-3 minutes)
3. **Check participant emails** for post-meeting summary
4. **Verify content**:
   - Executive summary present
   - Decisions listed
   - Action items personalized
   - Risks and next steps included

### Test Briefing Packs

#### Option 1: Wait for Scheduled Run

1. **Schedule a meeting** for tomorrow (24-30 hours out)
2. **Enable meeting_prep** in your settings
3. **Wait for 10 AM UTC** the next day
4. **Check email** for briefing pack
5. **Verify content**:
   - Previous meetings listed
   - Open action items shown
   - Pending decisions included
   - Suggested agenda present

#### Option 2: Manual Trigger (Testing)

```bash
# In Azure Portal
# Go to Function App > recall_send_briefing_packs > Test/Run
# Click "Run" to execute immediately
```

### Test API Endpoints

#### Get Briefing Pack

```bash
curl -X GET "https://app.webuildyourai.ai/recall/prep/briefing/MEETING_ID?user_id=USER_EMAIL&code=FUNCTION_KEY"
```

#### Suggest Agenda

```bash
curl -X POST "https://app.webuildyourai.ai/recall/prep/agenda-suggest?code=FUNCTION_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "user@example.com",
    "participants": ["user1@example.com", "user2@example.com"]
  }'
```

---

## Monitoring

### Check Email Delivery

**Cosmos DB Query**:
```sql
-- In recall-email-delivery container
SELECT * FROM c
WHERE c.delivery_status = 'failed'
ORDER BY c.created_at DESC
```

### Check Briefing Pack Generation

**Cosmos DB Query**:
```sql
-- In recall-meeting-prep container
SELECT c.meeting_id, c.briefing_pack.sent_at, c.briefing_pack.delivery_status
FROM c
ORDER BY c.created_at DESC
```

### Function App Logs

```bash
# Azure CLI
az functionapp logs tail --name api-recall-uksouth --resource-group webuildyourai-rg

# Or use Azure Portal > Function App > Log stream
```

### Key Log Prefixes

- `[EMAIL]` - Email service operations
- `[EMAIL-HELPER]` - Post-meeting email sending
- `[MEETING-PREP]` - Briefing pack generation
- `[BRIEFING-TIMER]` - Timer function execution
- `[AI-EXTRACTION]` - AI extraction pipeline

---

## Configuration

### Email Settings (per user)

```json
{
  "post_meeting_emails": {
    "enabled": true,              // Master toggle
    "send_to_all_participants": true,  // Send to all or just organizer
    "personalize_action_items": true   // Filter action items per person
  }
}
```

### Meeting Prep Settings (per user)

```json
{
  "meeting_prep": {
    "enabled": true,                    // Master toggle
    "briefing_timing_hours": 24,        // Send N hours before meeting
    "email_notifications": true,        // Send via email
    "include_historical_context": true, // Include previous meetings
    "auto_generate_agenda": true,       // Generate AI agenda
    "smart_scheduling_enabled": true    // Include timing analysis
  }
}
```

### Timer Schedule

To change briefing pack sending time:

Edit `recall_send_briefing_packs/function.json`:
```json
{
  "schedule": "0 0 10 * * *"  // Cron: ss mm hh * * *
}
```

Examples:
- `0 0 9 * * *` - 9:00 AM UTC daily
- `0 30 10 * * *` - 10:30 AM UTC daily
- `0 0 8 * * 1-5` - 8:00 AM UTC weekdays only

---

## Troubleshooting

### Post-Meeting Emails Not Sending

**Symptom**: Meeting completes but no emails sent

**Check**:
1. User settings: `post_meeting_emails.enabled = true`
2. Function logs for `[EMAIL-HELPER]` errors
3. Key Vault secrets: `ACS-CONNECTION-STRING`, `ACS-EMAIL-SENDER`
4. ACS domain verification status

**Fix**:
```bash
# Check if email_summary is being generated
# In Cosmos: recall-extractions container
SELECT c.extraction_results.email_summary FROM c WHERE c.meeting_id = 'MEETING_ID'
```

### Briefing Packs Not Generating

**Symptom**: No briefing packs sent 24 hours before meeting

**Check**:
1. Timer function enabled in Azure Portal
2. Meeting status is `scheduled`
3. Meeting is 24-30 hours in the future
4. User settings: `meeting_prep.enabled = true`

**Fix**:
```bash
# Manually trigger timer function in Azure Portal
# Function App > recall_send_briefing_packs > Test/Run > Run
```

### Historical Meetings Not Found

**Symptom**: Briefing pack shows no previous meetings

**Possible Cause**: Participant matching algorithm

**Check**:
- Participants have completed meetings in the past
- Participant emails match exactly
- At least 2 participants overlap

**Note**: This is expected for first-time meeting groups

### AI Agenda Generation Fails

**Symptom**: Suggested agenda is generic or empty

**Check**:
1. OpenAI API key in Key Vault
2. Function logs for OpenAI API errors
3. Previous meetings exist for context

**Fallback**: System uses generic agenda when AI fails

---

## Rollback

If you need to rollback:

### Disable Features

```json
{
  "post_meeting_emails": {"enabled": false},
  "meeting_prep": {"enabled": false}
}
```

### Disable Timer Function

Azure Portal → Function App → `recall_send_briefing_packs` → **Disable**

### Revert Code

```bash
git revert HEAD~1
func azure functionapp publish api-recall-uksouth
```

---

## Performance

### Email Sending

- **Post-meeting**: Sends within 2-5 minutes of extraction completion
- **Briefing packs**: Sends at 10 AM UTC daily (configurable)
- **Concurrency**: Handles 50+ concurrent meetings

### Resource Usage

- **Cosmos RU/s**: +200 RU/s for new containers (minimal impact)
- **Function execution**: +10-30 seconds per meeting for emails
- **Storage**: ~5 KB per briefing pack

### Costs (Estimated)

- **ACS Email**: $0.00025 per email (4,000 free emails/month)
- **Cosmos DB**: ~$5/month for new containers (400 RU/s)
- **Function execution**: Negligible (within free tier)

**Total**: ~$5-10/month additional cost

---

## Support & Maintenance

### Regular Maintenance

- **Weekly**: Check email delivery stats
- **Monthly**: Review failed emails in Cosmos DB
- **Quarterly**: Analyze user settings adoption

### Updates

- **ACS SDK**: Update `azure-communication-email` package regularly
- **OpenAI models**: Update model names in code if needed
- **Function runtime**: Keep Azure Functions runtime updated

### Backup

- **Cosmos DB**: Enable automatic backups (already configured)
- **Key Vault**: Secrets are versioned automatically
- **Code**: Use git tags for releases

---

## Next Steps

1. ✅ Deploy to production
2. 📊 Monitor email delivery for 1 week
3. 📝 Gather user feedback
4. 🔄 Iterate on agenda generation prompts
5. 📈 Add analytics dashboard (optional)
6. 🌐 Build frontend UI for briefing packs (optional)

---

## Questions?

Check the full implementation plan: `IMPLEMENTATION_PLAN.md`
Azure setup instructions: `scripts/manual-setup-instructions.md`
Code documentation: In-line comments in source files
