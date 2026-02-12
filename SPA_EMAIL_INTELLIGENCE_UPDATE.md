# SPA Update Brief: Email Intelligence for Action Item Completion Detection

## Overview

The backend now supports **Email Intelligence** - a feature that scans participant emails via Microsoft Graph API to detect which action items from previous meetings have been completed, and surfaces this in briefing packs. The briefing pack no longer shows a flat list of "all open" items - it now splits into **"Done Since Last Meeting"** (with evidence) and **"Still Outstanding"** (with urgency).

This document describes all SPA changes needed to support this new backend capability.

**Backend Base URL (Sandbox):** `https://sandbox-recall-uksouth.azurewebsites.net/api`

---

## Summary of Backend Changes

### Modified Endpoints
| Endpoint | Change |
|----------|--------|
| `GET /prep/briefing/{meeting_id}` | Response now includes `completed_action_items`, `email_intelligence_summary` |
| `POST /recall/settings` | Default settings now include `email_intelligence` block |
| `PATCH /recall/settings/{user_id}` | Accepts `email_intelligence` settings updates |
| `POST /recall/calendar/oauth/init` (Microsoft) | OAuth scope now includes `Mail.Read` |

### New Endpoints
| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/recall/action-items/status/{meeting_id}` | GET | Get completion statuses for all action items from a meeting |
| `/recall/action-items/scan` | POST | Trigger on-demand email intelligence scan |

---

## 1. TypeScript Model Updates

### Updated: `BriefingPackContent`

```typescript
// BEFORE
export interface BriefingPackContent {
  previous_meetings: PreviousMeeting[]
  open_action_items: OpenActionItem[]
  pending_decisions: PendingDecision[]
  suggested_agenda: string[]
  smart_scheduling_suggestions: SmartSchedulingSuggestions | null
}

// AFTER
export interface BriefingPackContent {
  previous_meetings: PreviousMeeting[]
  open_action_items: OpenActionItem[]
  completed_action_items: CompletedActionItem[]       // NEW
  pending_decisions: PendingDecision[]
  suggested_agenda: string[]
  smart_scheduling_suggestions: SmartSchedulingSuggestions | null
  email_intelligence_summary: EmailIntelligenceSummary | null  // NEW
}
```

### Updated: `OpenActionItem`

```typescript
// BEFORE
export interface OpenActionItem {
  task: string
  assignee: string
  due_date: string | null
  priority: 'high' | 'medium' | 'low'
  from_meeting_id: string
  from_meeting_date: string
  from_meeting_title?: string
  status: 'open' | 'overdue'
}

// AFTER - status now includes 'in_progress'
export interface OpenActionItem {
  task: string
  assignee: string
  due_date: string | null
  priority: 'high' | 'medium' | 'low'
  from_meeting_id: string
  from_meeting_date: string
  from_meeting_title?: string
  status: 'open' | 'overdue' | 'in_progress'     // UPDATED
  evidence_summary?: string                        // NEW - partial evidence note
}
```

### New: `CompletedActionItem`

```typescript
export interface CompletedActionItem {
  task: string
  assignee: string
  due_date: string | null
  priority: 'high' | 'medium' | 'low'
  from_meeting_id: string
  from_meeting_date: string
  from_meeting_title?: string
  status: 'completed'
  confidence: number           // 0.0-1.0, typically >0.8 for completed
  evidence_summary: string     // e.g. "John emailed proposal on Feb 5"
  evidence_email_subject?: string  // Subject of the confirming email
  evidence_date?: string       // ISO datetime of the evidence email
}
```

### New: `EmailIntelligenceSummary`

```typescript
export interface EmailIntelligenceSummary {
  items_scanned: number        // Total action items evaluated
  completed_detected: number   // Items detected as completed
  last_scanned_at: string      // ISO datetime of last email scan
  source: 'email_intelligence'
}
```

### New: `EmailIntelligenceSettings`

```typescript
export interface EmailIntelligenceSettings {
  enabled: boolean             // Default: false (opt-in only)
  scan_frequency_hours: number // Default: 12
  mail_read_consented: boolean // Whether user re-authorized with Mail.Read scope
}
```

### Updated: `UserSettings`

```typescript
// BEFORE
export interface UserSettings {
  user_id: string
  client_id: string
  settings: {
    meeting_prep: MeetingPrepSettings
    post_meeting_emails: PostMeetingEmailSettings
    anonymisation?: boolean
    default_template_id?: string
  }
  created_at: string
  updated_at: string
}

// AFTER
export interface UserSettings {
  user_id: string
  client_id: string
  settings: {
    meeting_prep: MeetingPrepSettings
    post_meeting_emails: PostMeetingEmailSettings
    email_intelligence: EmailIntelligenceSettings   // NEW
    anonymisation?: boolean
    default_template_id?: string
  }
  created_at: string
  updated_at: string
}
```

### New: `ActionItemStatusResponse`

```typescript
export interface ActionItemStatusResponse {
  meeting_id: string
  total_items: number
  completed_count: number
  in_progress_count: number
  open_count: number
  statuses: ActionItemStatus[]
  last_scanned_at: string | null
}

export interface ActionItemStatus {
  id: string
  meeting_id: string
  user_id: string
  action_item_task: string
  action_item_assignee: string
  status: 'completed' | 'in_progress' | 'open' | 'overdue'
  confidence: number
  evidence_summary: string | null
  evidence_email_subject: string | null
  evidence_date: string | null
  last_scanned_at: string
  created_at: string
  updated_at: string
}
```

### New: `EmailScanRequest` / `EmailScanResponse`

```typescript
export interface EmailScanRequest {
  user_id: string
  meeting_id?: string  // If omitted, scans all meetings for user
}

// Response when meeting_id is provided
export interface EmailScanMeetingResponse {
  meeting_id: string
  items_scanned: number
  results: ActionItemStatus[]
}

// Response when meeting_id is omitted (bulk scan)
export interface EmailScanBulkResponse {
  user_id: string
  meetings_found: number
  scanned: number
  skipped: number
  errors: number
  scanned_at: string
}
```

### Updated: `BriefingPackResponse`

```typescript
// BEFORE
export interface BriefingPackResponse {
  success: boolean
  meeting_id: string
  user_id: string
  participants: string[]
  scheduled_start: string
  briefing_pack: BriefingPackContent
  created_at: string
  updated_at: string
}

// AFTER
export interface BriefingPackResponse {
  meeting_id: string
  scheduled_start: string
  participants: string[]
  briefing_pack: BriefingPackContent
  completed_action_items: CompletedActionItem[]            // NEW - top-level convenience
  email_intelligence_summary: EmailIntelligenceSummary | null  // NEW - top-level convenience
  generated_at: string
  sent_at: string | null
  delivery_status: string
}
```

### Updated: API Endpoints

```typescript
export const API_ENDPOINTS = {
  // Existing endpoints (unchanged)
  getBriefingPack: (meetingId: string) => `/prep/briefing/${meetingId}`,
  suggestAgenda: () => `/prep/agenda-suggest`,
  createQuestionnaire: (meetingId: string) => `/prep/questionnaire/${meetingId}`,
  submitQuestionnaireResponse: (meetingId: string) => `/prep/questionnaire/${meetingId}/respond`,
  getQuestionnaire: (meetingId: string) => `/prep/questionnaire/${meetingId}`,
  getSettings: (userId: string) => `/settings/${userId}`,
  updateSettings: (userId: string) => `/settings/${userId}`,

  // NEW: Email Intelligence endpoints
  getActionItemStatus: (meetingId: string) => `/recall/action-items/status/${meetingId}`,
  triggerEmailScan: () => `/recall/action-items/scan`,
} as const
```

### Updated: Helper Types

```typescript
// BEFORE
export type Priority = 'high' | 'medium' | 'low'

// ADD
export type ActionItemStatus = 'open' | 'overdue' | 'in_progress' | 'completed'
export type ConfidenceLevel = 'high' | 'medium' | 'low'

export const getConfidenceLevel = (confidence: number): ConfidenceLevel => {
  if (confidence >= 0.8) return 'high'
  if (confidence >= 0.4) return 'medium'
  return 'low'
}

export const isCompleted = (item: OpenActionItem | CompletedActionItem): item is CompletedActionItem => {
  return item.status === 'completed'
}
```

---

## 2. New API Client Functions

```typescript
// Fetch action item completion statuses for a meeting
const getActionItemStatus = async (
  meetingId: string,
  userId: string
): Promise<ActionItemStatusResponse> => {
  const response = await fetch(
    `${API_BASE_URL}/recall/action-items/status/${meetingId}?user_id=${encodeURIComponent(userId)}`,
    {
      headers: {
        'Content-Type': 'application/json',
        'x-functions-key': API_CONFIG.functionKey || '',
      },
    }
  )
  if (!response.ok) throw new Error(`API Error: ${response.status}`)
  return response.json()
}

// Trigger on-demand email intelligence scan
const triggerEmailScan = async (
  userId: string,
  meetingId?: string
): Promise<EmailScanMeetingResponse | EmailScanBulkResponse> => {
  const response = await fetch(
    `${API_BASE_URL}/recall/action-items/scan`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-functions-key': API_CONFIG.functionKey || '',
      },
      body: JSON.stringify({
        user_id: userId,
        meeting_id: meetingId,
      }),
    }
  )
  if (!response.ok) {
    const error = await response.json()
    throw new Error(error.error || `API Error: ${response.status}`)
  }
  return response.json()
}

// Update email intelligence settings
const updateEmailIntelligenceSettings = async (
  userId: string,
  settings: Partial<EmailIntelligenceSettings>
): Promise<UserSettings> => {
  const response = await fetch(
    `${API_BASE_URL}/settings/${userId}`,
    {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        'x-functions-key': API_CONFIG.functionKey || '',
      },
      body: JSON.stringify({
        settings: {
          email_intelligence: settings,
        },
      }),
    }
  )
  if (!response.ok) throw new Error(`API Error: ${response.status}`)
  return response.json()
}
```

---

## 3. UI Changes Required

### 3.1 Briefing Pack Viewer - Updated Action Items Section

**Replace** the current flat "Open Action Items" list with a **two-section layout**:

#### Section A: "Done Since Last Meeting" (new)
Show completed action items with green visual treatment and evidence.

```
Done Since Last Meeting (3 items)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [green card, left-border green]
  ~~Send proposal to client~~ [DONE]
  Assigned to: John | Confidence: High
  Evidence: John emailed proposal on Feb 5 (Re: Project Proposal)

  [green card, left-border green]
  ~~Update project timeline~~ [DONE]
  Assigned to: Sarah | Confidence: High
  Evidence: Timeline updated in shared document on Feb 7

  [green card, left-border green]
  ~~Schedule follow-up with vendor~~ [DONE]
  Assigned to: Mike | Confidence: Medium
  Evidence: Calendar invite sent to vendor on Feb 8

  Scanned via Email Intelligence | Last scan: Feb 10, 2026 at 6:00 AM
```

**Visual treatment:**
- Green left border (`#16a34a`)
- Light green background (`#f0fdf4`)
- Task text: strikethrough, gray color
- `[DONE]` badge: green, bold
- Evidence text: small, green color (`#059669`)
- Confidence label: "High" (>=0.8), "Medium" (0.4-0.8)

#### Section B: "Still Outstanding" (replaces old section)
Show remaining open/overdue/in-progress items.

```
Still Outstanding (4 items)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [red left-border card]
  Review budget proposal [OVERDUE]
  Assigned to: John | Due: Feb 10, 2026
  From: Q4 Planning Meeting (Jan 15)

  [orange left-border card]
  Draft marketing plan [IN PROGRESS]
  Assigned to: Sarah
  Note: Sarah started draft according to recent email

  [gray left-border card]
  Prepare demo environment
  Assigned to: Mike | Due: Feb 20, 2026
  From: Sprint Planning (Jan 28)

  [Scan Now] button (triggers on-demand scan)
```

**Visual treatment:**
- Overdue: red left border (`#dc2626`), red bold text, `[OVERDUE]` tag
- In Progress: orange left border (`#d97706`), `[IN PROGRESS]` tag
- Open: gray left border (`#e5e7eb`), normal text
- "Scan Now" button at the bottom triggers `POST /recall/action-items/scan`

#### Section C: Email Intelligence Badge (new)
Small metadata banner at the bottom of the action items area.

```
[shield icon] Email Intelligence Active | Last scan: 2 hours ago | 7 items scanned, 3 completed detected
```

If email intelligence is NOT enabled, show instead:
```
[info icon] Enable Email Intelligence in Settings to auto-detect completed action items
[Enable] link -> navigates to settings
```

---

### 3.2 Settings Page - New "Email Intelligence" Panel

Add a new settings section below "Meeting Preparation":

```
Email Intelligence
━━━━━━━━━━━━━━━━━━━━━━━━

Automatically scan your email to detect which action items from
previous meetings have been completed. Only email subject lines
and previews are analyzed - full email content is never stored.

☐ Enable email intelligence
  Requires Microsoft Mail.Read permission.
  You will be asked to re-authorize your calendar connection.

Scan Frequency
  [Dropdown: Every 6 hours | Every 12 hours (default) | Every 24 hours]

Privacy Notice:
  - Only emails to/from meeting participants are scanned
  - Only subject lines and previews are read (not full body)
  - Raw email content is never stored
  - Only AI-generated evidence summaries are saved
  - You can disable this at any time

[Save Settings]
```

**Behavior:**
1. When user toggles "Enable email intelligence" ON:
   - If `mail_read_consented` is `false`, show a modal explaining the permission:
     ```
     Additional Permission Required

     To scan your emails for action item completion, we need the
     Microsoft Mail.Read permission. You will be redirected to
     Microsoft to grant this access.

     What we do:
     - Read email subject lines and previews only
     - Filter to meeting participant emails only
     - Look for evidence that action items were completed

     What we DON'T do:
     - Read full email body content
     - Store any raw email data
     - Access emails unrelated to your meetings

     [Cancel] [Grant Permission]
     ```
   - "Grant Permission" triggers the OAuth flow via `POST /recall/calendar/oauth/init` with `provider: "microsoft_outlook"`
   - After successful OAuth callback, update settings:
     ```json
     {
       "settings": {
         "email_intelligence": {
           "enabled": true,
           "mail_read_consented": true,
           "scan_frequency_hours": 12
         }
       }
     }
     ```

2. When user toggles OFF:
   - Call PATCH settings with `"enabled": false`
   - Don't revoke `mail_read_consented` (so they can re-enable without re-auth)

3. Scan frequency dropdown maps to `scan_frequency_hours`:
   - "Every 6 hours" = 6
   - "Every 12 hours" = 12
   - "Every 24 hours" = 24

---

### 3.3 Meeting Details Page - "Scan Now" Button

Add a button on the meeting details page (or briefing pack viewer) that allows users to trigger an on-demand email scan:

```
[Scan Emails for Completions]
```

**Flow:**
1. User clicks button
2. Show loading state: "Scanning emails for completed action items..."
3. Call `POST /recall/action-items/scan` with `user_id` and `meeting_id`
4. On success, refresh the briefing pack / action item status display
5. Show toast: "Scan complete: found X completed items"

**Error states:**
- If email intelligence not enabled: "Enable Email Intelligence in Settings first"
- If Mail.Read not consented: "Please re-authorize your calendar connection with email access"
- If scan fails: "Email scan failed. Please try again later."

---

### 3.4 Action Item Status Detail View (Optional Enhancement)

For power users, add a dedicated status page accessible from the briefing pack:

**Route:** `/meetings/{meetingId}/action-items`

**Backend:** `GET /recall/action-items/status/{meetingId}?user_id={userId}`

```
Action Item Completion Tracker
Meeting: Q1 Planning Review (Jan 15, 2026)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Summary: 7 total | 3 completed | 1 in progress | 2 open | 1 overdue
Last scanned: Feb 10, 2026 at 6:00 AM

[Progress bar: |████████████░░░░░░░░| 43% complete]

┌────────────────────────────────────────────────────────────────┐
│ Task                  │ Assignee │ Status      │ Confidence   │
├───────────────────────┼──────────┼─────────────┼──────────────┤
│ Send proposal         │ John     │ ✓ Completed │ 92%          │
│ Update timeline       │ Sarah    │ ✓ Completed │ 88%          │
│ Schedule vendor call  │ Mike     │ ✓ Completed │ 75%          │
│ Draft marketing plan  │ Sarah    │ ~ In Prog   │ 55%          │
│ Review budget         │ John     │ ! Overdue   │ 10%          │
│ Prepare demo          │ Mike     │ ○ Open      │ 5%           │
│ Finalize contracts    │ Alice    │ ○ Open      │ 0%           │
└────────────────────────────────────────────────────────────────┘

[Scan Now] [Export CSV]

Click any row to see evidence details:

┌─────────────────────────────────────────────────────┐
│ Send proposal to client                              │
│                                                      │
│ Status: Completed (92% confidence)                   │
│ Assignee: John                                       │
│ Evidence: John emailed proposal on Feb 5             │
│ Email: "Re: Project Proposal - Final Version"        │
│ Date: Feb 5, 2026 at 2:30 PM                        │
│                                                      │
│ From meeting: Q4 Planning Review (Jan 15, 2026)      │
└─────────────────────────────────────────────────────┘
```

---

## 4. State Management Updates

### New State

```typescript
interface EmailIntelligenceState {
  enabled: boolean
  mailReadConsented: boolean
  scanFrequencyHours: number
  lastScanAt: string | null
  scanning: boolean
  scanError: string | null
}

interface ActionItemTrackerState {
  meetingId: string
  statuses: ActionItemStatus[]
  completedCount: number
  openCount: number
  loading: boolean
  error: string | null
}
```

### Updated BriefingPackState

```typescript
// BEFORE
interface BriefingPackState {
  meetingId: string
  briefingPack: BriefingPackContent | null
  loading: boolean
  error: string | null
}

// AFTER
interface BriefingPackState {
  meetingId: string
  briefingPack: BriefingPackContent | null
  completedActionItems: CompletedActionItem[]     // NEW
  emailIntelligenceSummary: EmailIntelligenceSummary | null  // NEW
  scanning: boolean                                // NEW - for scan button
  loading: boolean
  error: string | null
}
```

---

## 5. Component Architecture

### New Components

```
src/
  components/
    briefing-pack/
      BriefingPackViewer.tsx          # UPDATED - handles both sections
      CompletedActionItemsList.tsx    # NEW - green "done" section
      OutstandingActionItemsList.tsx  # UPDATED - replaces old OpenActionItemsList
      EmailIntelligenceBadge.tsx     # NEW - metadata banner
      ScanNowButton.tsx             # NEW - triggers on-demand scan
    settings/
      EmailIntelligenceSettings.tsx  # NEW - settings panel
      MailReadConsentModal.tsx       # NEW - permission grant modal
    action-items/
      ActionItemStatusPage.tsx      # NEW - detailed status view (optional)
      ActionItemStatusTable.tsx     # NEW - sortable table
      ActionItemDetailCard.tsx      # NEW - evidence detail popup
```

### Component Details

#### `CompletedActionItemsList`
```typescript
interface CompletedActionItemsListProps {
  items: CompletedActionItem[]
  emailIntelligenceSummary: EmailIntelligenceSummary | null
}
```

Renders the green "Done Since Last Meeting" section. Each item shows:
- Strikethrough task text
- [DONE] badge
- Assignee
- Confidence level (High/Medium)
- Evidence summary
- Evidence email subject (if available)

#### `OutstandingActionItemsList`
```typescript
interface OutstandingActionItemsListProps {
  items: OpenActionItem[]
  onScanNow: () => void
  scanning: boolean
  emailIntelligenceEnabled: boolean
}
```

Renders the "Still Outstanding" section with color-coded status. Includes "Scan Now" button if email intelligence is enabled.

#### `EmailIntelligenceBadge`
```typescript
interface EmailIntelligenceBadgeProps {
  summary: EmailIntelligenceSummary | null
  enabled: boolean
  onNavigateToSettings: () => void
}
```

Small metadata bar showing scan status or "Enable" CTA.

#### `ScanNowButton`
```typescript
interface ScanNowButtonProps {
  userId: string
  meetingId: string
  onScanComplete: (results: ActionItemStatus[]) => void
  disabled?: boolean
}
```

Button with loading state that calls the scan endpoint and refreshes data.

#### `EmailIntelligenceSettings`
```typescript
interface EmailIntelligenceSettingsProps {
  settings: EmailIntelligenceSettings
  onSave: (settings: Partial<EmailIntelligenceSettings>) => void
  onRequestMailPermission: () => void
  saving: boolean
}
```

Settings panel with toggle, frequency dropdown, privacy notice, and consent flow.

#### `MailReadConsentModal`
```typescript
interface MailReadConsentModalProps {
  open: boolean
  onClose: () => void
  onGrantPermission: () => void
}
```

Modal explaining what email access means and linking to OAuth flow.

---

## 6. Visual Design Specifications

### Color Tokens for Email Intelligence

```css
/* Completed items */
--completed-bg: #f0fdf4;
--completed-border: #16a34a;
--completed-text: #166534;
--completed-badge: #16a34a;
--completed-evidence: #059669;

/* In-progress items */
--in-progress-border: #d97706;
--in-progress-text: #92400e;
--in-progress-badge: #d97706;

/* Overdue items */
--overdue-border: #dc2626;
--overdue-text: #991b1b;
--overdue-badge: #dc2626;

/* Open items */
--open-border: #e5e7eb;
--open-text: #374151;

/* Intelligence badge */
--intel-bg: #eff6ff;
--intel-border: #3b82f6;
--intel-text: #1e40af;

/* Confidence indicators */
--confidence-high: #16a34a;
--confidence-medium: #d97706;
--confidence-low: #6b7280;
```

### Status Icons

| Status | Icon | Color |
|--------|------|-------|
| Completed | Checkmark circle (filled) | Green |
| In Progress | Clock / spinner | Orange |
| Open | Circle (empty) | Gray |
| Overdue | Exclamation triangle | Red |

### Confidence Display

| Range | Label | Color | Tooltip |
|-------|-------|-------|---------|
| >= 0.8 | High | Green | "Strong email evidence found" |
| 0.4 - 0.79 | Medium | Orange | "Some evidence found, may need confirmation" |
| < 0.4 | Low | Gray | "Minimal evidence" |

---

## 7. Implementation Checklist

### Priority 1: Briefing Pack Updates (Must Have)
- [ ] Update `BriefingPackContent` TypeScript interface
- [ ] Add `CompletedActionItem` interface
- [ ] Add `EmailIntelligenceSummary` interface
- [ ] Create `CompletedActionItemsList` component
  - [ ] Green card styling with strikethrough
  - [ ] Evidence display
  - [ ] Confidence badge
- [ ] Update `OutstandingActionItemsList` component
  - [ ] Support `in_progress` status
  - [ ] Color-coded by status (overdue=red, in_progress=orange, open=gray)
- [ ] Add `EmailIntelligenceBadge` component
  - [ ] Show scan metadata when enabled
  - [ ] Show "Enable" CTA when disabled
- [ ] Update briefing pack viewer layout to show both sections

### Priority 2: Settings Page (Must Have)
- [ ] Add `EmailIntelligenceSettings` interface
- [ ] Update `UserSettings` interface
- [ ] Create `EmailIntelligenceSettings` component
  - [ ] Enable/disable toggle
  - [ ] Scan frequency dropdown
  - [ ] Privacy notice
- [ ] Create `MailReadConsentModal` component
  - [ ] Explanation text
  - [ ] Grant permission button -> OAuth flow
- [ ] Wire up settings save to PATCH endpoint

### Priority 3: On-Demand Scan (Should Have)
- [ ] Create `ScanNowButton` component
  - [ ] Loading state during scan
  - [ ] Success toast with results
  - [ ] Error handling
- [ ] Add scan button to briefing pack viewer
- [ ] Add scan button to meeting details page
- [ ] Wire up to `POST /recall/action-items/scan`

### Priority 4: Action Item Status Page (Nice to Have)
- [ ] Create `ActionItemStatusPage`
- [ ] Create `ActionItemStatusTable` with sorting
- [ ] Create `ActionItemDetailCard` with evidence
- [ ] Add route `/meetings/{meetingId}/action-items`
- [ ] Wire up to `GET /recall/action-items/status/{meetingId}`
- [ ] Progress bar visualization
- [ ] CSV export

---

## 8. API Request/Response Examples

### GET Briefing Pack (Updated Response)

```bash
curl -X GET \
  "https://sandbox-recall-uksouth.azurewebsites.net/api/prep/briefing/{meeting_id}?user_id=user@example.com" \
  -H "x-functions-key: YOUR_KEY"
```

```json
{
  "meeting_id": "abc123",
  "scheduled_start": "2026-02-12T14:00:00Z",
  "participants": ["user@example.com"],
  "briefing_pack": {
    "previous_meetings": [...],
    "open_action_items": [
      {
        "task": "Review budget proposal",
        "assignee": "John",
        "due_date": "2026-02-10T00:00:00Z",
        "priority": "high",
        "from_meeting_id": "mtg_456",
        "from_meeting_date": "2026-01-15T14:00:00Z",
        "from_meeting_title": "Q4 Planning",
        "status": "overdue"
      },
      {
        "task": "Draft marketing plan",
        "assignee": "Sarah",
        "due_date": null,
        "priority": "medium",
        "from_meeting_id": "mtg_456",
        "from_meeting_date": "2026-01-15T14:00:00Z",
        "from_meeting_title": "Q4 Planning",
        "status": "in_progress",
        "evidence_summary": "Sarah started draft according to recent email"
      }
    ],
    "completed_action_items": [
      {
        "task": "Send proposal to client",
        "assignee": "John",
        "due_date": "2026-02-05T00:00:00Z",
        "priority": "high",
        "from_meeting_id": "mtg_456",
        "from_meeting_date": "2026-01-15T14:00:00Z",
        "from_meeting_title": "Q4 Planning",
        "status": "completed",
        "confidence": 0.92,
        "evidence_summary": "John emailed proposal on Feb 5",
        "evidence_email_subject": "Re: Project Proposal",
        "evidence_date": "2026-02-05T14:30:00Z"
      }
    ],
    "pending_decisions": [...],
    "suggested_agenda": [...],
    "smart_scheduling_suggestions": {...},
    "email_intelligence_summary": {
      "items_scanned": 7,
      "completed_detected": 3,
      "last_scanned_at": "2026-02-10T06:00:00Z",
      "source": "email_intelligence"
    }
  },
  "completed_action_items": [...],
  "email_intelligence_summary": {...},
  "generated_at": "2026-02-11T10:00:00Z",
  "sent_at": null,
  "delivery_status": "on_demand"
}
```

### GET Action Item Status

```bash
curl -X GET \
  "https://sandbox-recall-uksouth.azurewebsites.net/api/recall/action-items/status/{meeting_id}?user_id=user@example.com" \
  -H "x-functions-key: YOUR_KEY"
```

```json
{
  "meeting_id": "mtg_456",
  "total_items": 7,
  "completed_count": 3,
  "in_progress_count": 1,
  "open_count": 3,
  "statuses": [
    {
      "id": "status_mtg_456_a1b2c3d4e5f6",
      "meeting_id": "mtg_456",
      "user_id": "user@example.com",
      "action_item_task": "Send proposal to client",
      "action_item_assignee": "John",
      "status": "completed",
      "confidence": 0.92,
      "evidence_summary": "John emailed proposal on Feb 5",
      "evidence_email_subject": "Re: Project Proposal",
      "evidence_date": "2026-02-05T14:30:00Z",
      "last_scanned_at": "2026-02-10T06:00:00Z",
      "created_at": "2026-02-08T06:00:00Z",
      "updated_at": "2026-02-10T06:00:00Z"
    }
  ],
  "last_scanned_at": "2026-02-10T06:00:00Z"
}
```

### POST Trigger Email Scan

```bash
curl -X POST \
  "https://sandbox-recall-uksouth.azurewebsites.net/api/recall/action-items/scan" \
  -H "Content-Type: application/json" \
  -H "x-functions-key: YOUR_KEY" \
  -d '{"user_id": "user@example.com", "meeting_id": "mtg_456"}'
```

```json
{
  "meeting_id": "mtg_456",
  "items_scanned": 7,
  "results": [
    {
      "id": "status_mtg_456_a1b2c3d4e5f6",
      "action_item_task": "Send proposal to client",
      "action_item_assignee": "John",
      "status": "completed",
      "confidence": 0.92,
      "evidence_summary": "John emailed proposal on Feb 5"
    }
  ]
}
```

### PATCH Settings (Enable Email Intelligence)

```bash
curl -X PATCH \
  "https://sandbox-recall-uksouth.azurewebsites.net/api/settings/user@example.com" \
  -H "Content-Type: application/json" \
  -H "x-functions-key: YOUR_KEY" \
  -d '{
    "settings": {
      "email_intelligence": {
        "enabled": true,
        "scan_frequency_hours": 12,
        "mail_read_consented": true
      }
    }
  }'
```

---

## 9. Error Handling

| Scenario | HTTP Status | Error Message | UI Action |
|----------|-------------|---------------|-----------|
| Email intelligence not enabled | 403 | "Email intelligence is not enabled for this user" | Show "Enable in Settings" link |
| Mail.Read not consented | 403 | "Mail.Read consent not granted" | Show consent modal |
| User settings not found | 404 | "User settings not found" | Show "Create Settings" flow |
| No action items found | 200 | Empty statuses array | Show "No action items to track" |
| Scan rate limited | 200 | Returns cached results | Show "Recently scanned" badge |
| Graph API token expired | 200 | Empty email results, items remain "open" | Show "Re-authorize" prompt |
| Internal server error | 500 | "Internal server error" | Show generic error, retry button |

---

## 10. Testing Scenarios

### Happy Path
1. User enables email intelligence in settings
2. User grants Mail.Read permission via OAuth
3. Timer runs at 6AM, scans emails, detects 3/7 items completed
4. User opens briefing pack, sees "Done Since Last Meeting" with evidence
5. User clicks "Scan Now" to refresh before meeting
6. New scan detects 1 more completion, UI updates

### Edge Cases
1. User has email intelligence enabled but no previous meetings with action items
2. User has action items but no relevant emails found (all items remain "open")
3. AI agent returns low confidence (0.3) - item stays in "open" list
4. User disables email intelligence - completed items disappear from briefing, all shown as open
5. Multiple meetings with overlapping action items
6. User re-enables after disable - consent still valid, no re-auth needed

### Error Cases
1. Graph API token expired - graceful degradation, items show as "open"
2. OpenAI API failure - fallback to all items "open"
3. Cosmos DB container doesn't exist - log error, skip intelligence features
4. User has Google Calendar (not Microsoft) - email intelligence unavailable

---

## 11. Migration Notes

### Backward Compatibility
- The briefing pack response is **additive only** - new fields are added, no fields removed
- `open_action_items` still works as before for users without email intelligence
- `completed_action_items` defaults to empty array `[]` when no intelligence data exists
- `email_intelligence_summary` defaults to `null` when not available
- Existing settings without `email_intelligence` block will get defaults on next create/update

### Feature Flag Strategy
- Email intelligence is **opt-in** via settings (`enabled: false` by default)
- The UI should gracefully handle the `null` / empty states
- No need for a separate feature flag - the settings themselves serve as the flag

---

**Created:** 2026-02-11
**Backend Status:** Fully deployed to sandbox
**Sandbox URL:** https://sandbox-recall-uksouth.azurewebsites.net/api
**Ready for Frontend Integration:** YES
