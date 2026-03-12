# 🔐 Azure Setup Required

## Current Status: CODE COMPLETE ✅

All core code has been implemented! We need Azure access to complete the setup.

---

## What's Been Implemented

### ✅ Completed Components

1. **Email Service** (`shared/email_service.py`)
   - Azure Communication Services integration
   - HTML and plain text email templates
   - Briefing pack email renderer
   - Post-meeting summary email renderer
   - Delivery tracking

2. **Post-Meeting Email Automation**
   - Integration in `recall_process_ai_extraction/__init__.py`
   - Email helper functions (`shared/email_helpers.py`)
   - Participant personalization logic
   - Agent Builder workflow updated to run email_summary_writer agent

3. **Meeting Prep Service** (`shared/meeting_prep_service.py`)
   - Historical meeting finder
   - Open action items aggregation
   - Pending decisions extraction
   - AI-powered agenda generation
   - Smart scheduling analysis

4. **Timer-Triggered Briefing Delivery** (`recall_send_briefing_packs/`)
   - Daily timer function (10:00 AM UTC)
   - 24-hour advance briefing pack generation
   - Email sending to participants
   - Delivery tracking

5. **Database Models** (`shared/models.py`)
   - MeetingPrepRecord
   - BriefingPackContent
   - EmailDeliveryRecord
   - MeetingPrepSettings
   - PostMeetingEmailSettings

6. **Dependencies Updated** (`requirements.txt`)
   - Added `azure-communication-email`

---

## 🔑 Azure Setup Steps Needed

### Step 1: Azure Communication Services Setup

**Action Required**: Set up ACS in Azure Portal

1. **Create Azure Communication Services Resource**
   - Go to Azure Portal
   - Create new "Communication Services" resource
   - Note the connection string

2. **Configure Email Domain**
   - In ACS resource, go to "Email" → "Domains"
   - Either:
     - Use Azure subdomain (quick): `*.azurecomm.net`
     - OR configure custom domain: `meetings@webuildyourai.com` (requires DNS setup)

3. **Get Connection String**
   - Go to ACS resource → "Keys"
   - Copy the "Primary connection string"
   - **FORMAT**: `endpoint=https://...;accesskey=...`

4. **Get Sender Email Address**
   - After domain configuration, note the sender email address
   - **Example**: `DoNotReply@xxx-yyy-zzz.azurecomm.net`
   - **OR**: `meetings@webuildyourai.com` (if custom domain)

### Step 2: Add Secrets to Key Vault

**Action Required**: Add these secrets to Azure Key Vault

Navigate to your Key Vault (`https://webuildyourai.vault.azure.net/`)

Add these secrets:

```
Secret Name: ACS-CONNECTION-STRING
Secret Value: endpoint=https://YOUR-ACS.communication.azure.com/;accesskey=YOUR-KEY

Secret Name: ACS-EMAIL-SENDER
Secret Value: DoNotReply@xxx-yyy-zzz.azurecomm.net (or your custom domain email)
```

### Step 3: Create Cosmos DB Container

**Action Required**: Create new container in Cosmos DB

1. Go to Cosmos DB account: `recall-agent` database
2. Create new container:
   - **Container ID**: `recall-meeting-prep`
   - **Partition key**: `/meeting_id`
   - **Throughput**: 400 RU/s (autoscale) or shared with database

3. Create another container for email tracking:
   - **Container ID**: `recall-email-delivery`
   - **Partition key**: `/meeting_id`
   - **Throughput**: 400 RU/s (autoscale) or shared with database

### Step 4: Deploy Code

**Action Required**: Deploy the updated function app

```bash
# Install dependencies
pip install -r requirements.txt

# Deploy to Azure (use your deployment method)
func azure functionapp publish api-recall-uksouth
```

---

## 🧪 Testing After Deployment

### Test 1: Post-Meeting Email

1. Complete a meeting with the bot
2. Wait for AI extraction to complete
3. Check participant inboxes for post-meeting summary emails
4. Verify emails contain:
   - Executive summary
   - Key decisions
   - Personalized action items
   - Risks and next steps

### Test 2: Briefing Pack (Manual Trigger)

Since timer runs daily at 10 AM UTC, you can:

1. **Option A**: Wait for scheduled run
   - Create a meeting scheduled for tomorrow (24-30 hours out)
   - Enable meeting_prep in user settings
   - Wait for 10 AM UTC timer trigger

2. **Option B**: Manual test (via Azure Portal)
   - Go to Function App → `recall_send_briefing_packs`
   - Click "Test/Run"
   - Execute function manually
   - Check logs for output

### Test 3: Verify Email Delivery Tracking

```sql
-- Query Cosmos DB: recall-email-delivery container
SELECT * FROM c
WHERE c.email_type = 'post_meeting_summary'
ORDER BY c.sent_at DESC
```

---

## 📋 User Settings Configuration

Users need to enable these features in their settings.

### Enable Meeting Prep

Add to user's `recall-settings` document:

```json
{
  "settings": {
    "meeting_prep": {
      "enabled": true,
      "briefing_timing_hours": 24,
      "email_notifications": true,
      "include_historical_context": true,
      "auto_generate_agenda": true,
      "smart_scheduling_enabled": true
    },
    "post_meeting_emails": {
      "enabled": true,
      "send_to_all_participants": true,
      "personalize_action_items": true
    }
  }
}
```

---

## 🚨 Troubleshooting

### Email Not Sending

1. **Check Key Vault secrets are accessible**:
   - Verify managed identity has "Get" permission on secrets
   - Check secret names match exactly: `ACS-CONNECTION-STRING`, `ACS-EMAIL-SENDER`

2. **Check ACS connection string format**:
   - Must include both endpoint and accesskey
   - Format: `endpoint=https://...;accesskey=...`

3. **Check email domain is verified**:
   - In ACS resource, verify domain status is "Verified"
   - If using custom domain, DNS records must be configured

4. **Check logs**:
   - Function App logs: Look for `[EMAIL]` prefix
   - Service Bus dead letter queue for failed messages

### Briefing Packs Not Sending

1. **Check timer trigger is enabled**:
   - In Function App, verify `recall_send_briefing_packs` is enabled
   - Check timer schedule: `0 0 10 * * *` (10 AM UTC daily)

2. **Check user settings**:
   - Verify `meeting_prep.enabled = true` in user's settings
   - Verify `meeting_prep.email_notifications = true`

3. **Check meeting timing**:
   - Meetings must be 24-30 hours in the future
   - Status must be "scheduled"

4. **Check Cosmos DB container exists**:
   - Verify `recall-meeting-prep` container exists
   - Verify partition key is `/meeting_id`

---

## 🎯 Next Steps After Azure Setup

1. **Set up ACS and get credentials** ✋ (CURRENT STEP)
2. **Add secrets to Key Vault**
3. **Create Cosmos DB containers**
4. **Deploy code**
5. **Test with real meetings**
6. **Monitor logs and email delivery**
7. **Gather user feedback**
8. **Iterate and improve**

---

## 💬 Ready to Continue?

Once you've completed the Azure setup above, we can:

1. Test the email sending functionality
2. Verify briefing pack generation
3. Add API endpoints for manual briefing retrieval
4. Create documentation for end users
5. Build frontend integration (if needed)

**Let me know when Azure setup is complete and we'll continue with testing!**
