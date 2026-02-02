# Manual Azure Setup Instructions

If the PowerShell script doesn't work, follow these manual steps:

## Step 1: Create Azure Communication Services

1. Go to [Azure Portal](https://portal.azure.com)
2. Click **Create a resource**
3. Search for **Communication Services**
4. Click **Create**
5. Fill in:
   - **Resource group**: `webuildyourai-rg` (or your existing RG)
   - **Resource name**: `webuildyourai-acs`
   - **Data location**: United States
   - **Location**: UK South
6. Click **Review + Create** → **Create**

## Step 2: Configure Email Domain

### Option A: Use Azure Subdomain (Quick - 5 minutes)

1. Go to your ACS resource
2. Navigate to **Email** → **Domains**
3. Click **Add domain**
4. Select **Azure subdomain**
5. Choose a subdomain name (e.g., `webuildyourai`)
6. Click **Add**
7. Wait for provisioning (usually instant)
8. Note the sender email: `DoNotReply@[subdomain].azurecomm.net`

### Option B: Use Custom Domain (Advanced - requires DNS)

1. Go to your ACS resource
2. Navigate to **Email** → **Domains**
3. Click **Add domain**
4. Select **Custom domain**
5. Enter your domain: `webuildyourai.com`
6. Add the required DNS records to your domain provider:
   - **TXT record** for domain verification
   - **SPF record** for email authentication
   - **DKIM records** (2 CNAME records)
7. Wait for verification (can take up to 48 hours)
8. Set sender email: `meetings@webuildyourai.com`

## Step 3: Get ACS Connection String

1. Go to your ACS resource
2. Navigate to **Keys**
3. Copy the **Primary connection string**
4. Format: `endpoint=https://...communication.azure.com/;accesskey=...`

## Step 4: Add Secrets to Key Vault

1. Go to [Key Vault](https://portal.azure.com/#browse/Microsoft.KeyVault%2Fvaults)
2. Open your Key Vault: `webuildyourai`
3. Navigate to **Secrets**
4. Click **+ Generate/Import**

### Secret 1: ACS-CONNECTION-STRING

- **Name**: `ACS-CONNECTION-STRING`
- **Value**: `[paste connection string from Step 3]`
- Click **Create**

### Secret 2: ACS-EMAIL-SENDER

- **Name**: `ACS-EMAIL-SENDER`
- **Value**: `DoNotReply@[subdomain].azurecomm.net` OR `meetings@webuildyourai.com`
- Click **Create**

## Step 5: Create Cosmos DB Containers

1. Go to your Cosmos DB account
2. Navigate to **Data Explorer**
3. Expand `recall-agent` database

### Create Container 1: recall-meeting-prep

- Click **New Container**
- **Database**: Use existing `recall-agent`
- **Container id**: `recall-meeting-prep`
- **Partition key**: `/meeting_id`
- **Throughput**: 400 RU/s (Autoscale) or Database shared
- Click **OK**

### Create Container 2: recall-email-delivery

- Click **New Container**
- **Database**: Use existing `recall-agent`
- **Container id**: `recall-email-delivery`
- **Partition key**: `/meeting_id`
- **Throughput**: 400 RU/s (Autoscale) or Database shared
- Click **OK**

## Step 6: Verify Setup

### Check Key Vault Access

1. Go to your Function App: `api-recall-uksouth`
2. Navigate to **Identity** → **System assigned**
3. Verify **Status** is **On**
4. Go back to Key Vault → **Access policies**
5. Verify your Function App has **Get** permission on secrets

### Test ACS Email Domain

1. Go to ACS resource → **Email** → **Domains**
2. Verify domain status is **Verified** (green checkmark)
3. Click on the domain
4. Test sending an email (optional):
   - Click **Send test email**
   - Enter your email address
   - Click **Send**
   - Check your inbox

## Step 7: Deploy Function App

```bash
# From the project root directory
func azure functionapp publish api-recall-uksouth
```

Or use VS Code:
1. Install **Azure Functions** extension
2. Right-click on project folder
3. Select **Deploy to Function App**
4. Choose `api-recall-uksouth`

## Step 8: Enable Meeting Prep for Users

Update user settings in Cosmos DB (`recall-settings` container):

```json
{
  "id": "user@example.com",
  "user_id": "user@example.com",
  "settings": {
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
  }
}
```

## Troubleshooting

### Email not sending

**Check**: ACS domain verification
- Go to ACS → Email → Domains
- Status should be "Verified"

**Check**: Key Vault secrets
- Verify secrets exist and are spelled correctly
- Verify Function App has access

**Check**: Function App logs
- Go to Function App → **Log stream**
- Look for errors with `[EMAIL]` prefix

### Briefing packs not generating

**Check**: Timer function enabled
- Go to Function App → Functions
- Find `recall_send_briefing_packs`
- Verify it's **Enabled**

**Check**: Meeting timing
- Meetings must be 24-30 hours in the future
- Status must be "scheduled"

**Check**: User settings
- Verify `meeting_prep.enabled = true`
- Verify `meeting_prep.email_notifications = true`

## Next Steps

1. ✅ Azure setup complete
2. Schedule a test meeting (tomorrow)
3. Enable meeting_prep in your settings
4. Wait for 10 AM UTC or manually trigger timer
5. Check email inbox for briefing pack
6. Complete the meeting
7. Check for post-meeting summary email

## Support

If you encounter issues:
1. Check Function App logs
2. Check Cosmos DB for delivery tracking
3. Verify all secrets in Key Vault
4. Test ACS domain verification
