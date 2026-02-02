# Azure Communication Services Setup Script
# Run this script to configure ACS and add secrets to Key Vault

param(
    [Parameter(Mandatory=$false)]
    [string]$ResourceGroupName = "webuildyourai-rg",

    [Parameter(Mandatory=$false)]
    [string]$ACSName = "webuildyourai-acs",

    [Parameter(Mandatory=$false)]
    [string]$KeyVaultName = "webuildyourai",

    [Parameter(Mandatory=$false)]
    [string]$Location = "uksouth"
)

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Azure Communication Services Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Check if already logged in
$context = Get-AzContext
if (-not $context) {
    Write-Host "Logging into Azure..." -ForegroundColor Yellow
    Connect-AzAccount
}

Write-Host "Using subscription: $($context.Subscription.Name)" -ForegroundColor Green
Write-Host ""

# Step 1: Create or get ACS resource
Write-Host "[1/5] Creating Azure Communication Services resource..." -ForegroundColor Yellow

try {
    $acs = Get-AzCommunicationService -ResourceGroupName $ResourceGroupName -Name $ACSName -ErrorAction SilentlyContinue

    if (-not $acs) {
        Write-Host "Creating new ACS resource: $ACSName" -ForegroundColor Cyan
        $acs = New-AzCommunicationService -ResourceGroupName $ResourceGroupName -Name $ACSName -DataLocation "UnitedStates" -Location $Location
        Write-Host "✅ ACS resource created successfully" -ForegroundColor Green
    } else {
        Write-Host "✅ ACS resource already exists" -ForegroundColor Green
    }
} catch {
    Write-Host "❌ Failed to create ACS resource: $_" -ForegroundColor Red
    exit 1
}

# Step 2: Get ACS connection string
Write-Host ""
Write-Host "[2/5] Retrieving ACS connection string..." -ForegroundColor Yellow

try {
    $keys = Get-AzCommunicationServiceKey -ResourceGroupName $ResourceGroupName -Name $ACSName
    $connectionString = $keys.PrimaryConnectionString

    if ($connectionString) {
        Write-Host "✅ Connection string retrieved" -ForegroundColor Green
    } else {
        Write-Host "❌ Failed to retrieve connection string" -ForegroundColor Red
        exit 1
    }
} catch {
    Write-Host "❌ Failed to retrieve keys: $_" -ForegroundColor Red
    exit 1
}

# Step 3: Configure email domain
Write-Host ""
Write-Host "[3/5] Email Domain Configuration" -ForegroundColor Yellow
Write-Host ""
Write-Host "You need to configure an email domain in the Azure Portal:" -ForegroundColor Cyan
Write-Host "1. Go to: https://portal.azure.com" -ForegroundColor White
Write-Host "2. Navigate to: Communication Services > $ACSName > Email > Domains" -ForegroundColor White
Write-Host "3. Option A (Quick): Use Azure subdomain (*.azurecomm.net)" -ForegroundColor White
Write-Host "4. Option B (Custom): Configure custom domain (requires DNS setup)" -ForegroundColor White
Write-Host ""
Write-Host "Press Enter after you've configured the email domain..." -ForegroundColor Yellow
Read-Host

# Prompt for sender email
Write-Host ""
Write-Host "Enter the sender email address you configured:" -ForegroundColor Yellow
Write-Host "(e.g., DoNotReply@xxx-yyy-zzz.azurecomm.net or meetings@webuildyourai.com)" -ForegroundColor Cyan
$senderEmail = Read-Host "Sender Email"

if (-not $senderEmail) {
    Write-Host "❌ Sender email is required" -ForegroundColor Red
    exit 1
}

# Step 4: Add secrets to Key Vault
Write-Host ""
Write-Host "[4/5] Adding secrets to Key Vault..." -ForegroundColor Yellow

try {
    # Add ACS connection string
    Write-Host "Adding ACS-CONNECTION-STRING..." -ForegroundColor Cyan
    $secret = ConvertTo-SecureString -String $connectionString -AsPlainText -Force
    Set-AzKeyVaultSecret -VaultName $KeyVaultName -Name "ACS-CONNECTION-STRING" -SecretValue $secret
    Write-Host "✅ ACS-CONNECTION-STRING added" -ForegroundColor Green

    # Add sender email
    Write-Host "Adding ACS-EMAIL-SENDER..." -ForegroundColor Cyan
    $emailSecret = ConvertTo-SecureString -String $senderEmail -AsPlainText -Force
    Set-AzKeyVaultSecret -VaultName $KeyVaultName -Name "ACS-EMAIL-SENDER" -SecretValue $emailSecret
    Write-Host "✅ ACS-EMAIL-SENDER added" -ForegroundColor Green

} catch {
    Write-Host "❌ Failed to add secrets to Key Vault: $_" -ForegroundColor Red
    exit 1
}

# Step 5: Create Cosmos DB containers
Write-Host ""
Write-Host "[5/5] Creating Cosmos DB containers..." -ForegroundColor Yellow

try {
    # Get Cosmos account (assuming it exists)
    $cosmosAccountName = "webuildyourai-cosmos"  # Adjust if different

    # Create recall-meeting-prep container
    Write-Host "Creating recall-meeting-prep container..." -ForegroundColor Cyan
    try {
        New-AzCosmosDBSqlContainer -ResourceGroupName $ResourceGroupName -AccountName $cosmosAccountName `
            -DatabaseName "recall-agent" -Name "recall-meeting-prep" `
            -PartitionKeyPath "/meeting_id" -PartitionKeyKind Hash `
            -Throughput 400 -ErrorAction SilentlyContinue
        Write-Host "✅ recall-meeting-prep container created" -ForegroundColor Green
    } catch {
        Write-Host "⚠️  Container may already exist or check manually" -ForegroundColor Yellow
    }

    # Create recall-email-delivery container
    Write-Host "Creating recall-email-delivery container..." -ForegroundColor Cyan
    try {
        New-AzCosmosDBSqlContainer -ResourceGroupName $ResourceGroupName -AccountName $cosmosAccountName `
            -DatabaseName "recall-agent" -Name "recall-email-delivery" `
            -PartitionKeyPath "/meeting_id" -PartitionKeyKind Hash `
            -Throughput 400 -ErrorAction SilentlyContinue
        Write-Host "✅ recall-email-delivery container created" -ForegroundColor Green
    } catch {
        Write-Host "⚠️  Container may already exist or check manually" -ForegroundColor Yellow
    }

} catch {
    Write-Host "⚠️  Could not create Cosmos containers automatically" -ForegroundColor Yellow
    Write-Host "Please create them manually in the Azure Portal" -ForegroundColor Yellow
}

# Summary
Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "✅ SETUP COMPLETE!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Summary:" -ForegroundColor Cyan
Write-Host "- ACS Resource: $ACSName" -ForegroundColor White
Write-Host "- Sender Email: $senderEmail" -ForegroundColor White
Write-Host "- Key Vault Secrets: ACS-CONNECTION-STRING, ACS-EMAIL-SENDER" -ForegroundColor White
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "1. Deploy the Function App code" -ForegroundColor White
Write-Host "2. Enable meeting_prep in user settings" -ForegroundColor White
Write-Host "3. Test with a scheduled meeting" -ForegroundColor White
Write-Host ""
Write-Host "Deployment command:" -ForegroundColor Cyan
Write-Host "func azure functionapp publish api-recall-uksouth" -ForegroundColor White
Write-Host ""
