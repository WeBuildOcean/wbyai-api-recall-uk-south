# SPA Implementation Brief - Meeting Agents Frontend

## 🎯 Overview

The backend API now has **two AI-powered meeting agent systems** fully deployed to sandbox:

1. **Post-Meeting Email Automation Agent** - Sends personalized summaries AFTER meetings
2. **Meeting Preparation Agent** - Sends briefing packs BEFORE meetings

Your task is to build the frontend UI for these agents across **Phase 1 (MVP)** and **Phase 2 (Enhanced)**.

**Backend Base URL (Sandbox):** `https://sandbox-recall-uksouth.azurewebsites.net/api`

---

## 📦 Phase 1 Features (MVP) - Already Deployed

### Agent 1: Post-Meeting Email Automation Agent ✉️

**What it does:** Automatically sends personalized email summaries to all participants AFTER meeting completion.

**Backend Status:** ✅ Fully deployed and operational
- Triggers automatically after AI extraction completes
- Personalizes action items per participant
- Sends via Azure Communication Services
- Tracks delivery in Cosmos DB

**Frontend UI Needed:**

#### Settings Panel
Add to user settings page:
```
Post-Meeting Emails
━━━━━━━━━━━━━━━━━━━━━━
☑ Send me post-meeting summaries
☑ Send to all participants (if I'm the organizer)
☑ Personalize action items per participant
☐ Include full transcript in email

[Save Settings]
```

#### Email History Viewer (Optional)
Add to meeting details page:
```
📧 Email Delivery Status

Sent to 5 participants on Feb 2, 2026 at 3:45 PM

✓ alice@example.com - Delivered
✓ bob@example.com - Delivered
✓ carol@example.com - Delivered
⚠ david@example.com - Bounced
✓ eve@example.com - Delivered

[Resend Failed] [Preview Email]
```

---

### Agent 2: Meeting Preparation Agent 📋

**What it does:** Sends briefing packs 24 hours BEFORE scheduled meetings with historical context and AI-generated agendas.

**Backend Status:** ✅ Fully deployed and operational
- Timer function runs daily at 10 AM UTC
- Generates briefing packs with historical analysis
- Sends emails 24-30 hours before meetings
- Tracks delivery in Cosmos DB

**Frontend UI Needed:**

#### 2.1 Pre-Meeting Briefing Pack Viewer

**Backend Endpoint:** `GET /prep/briefing/{meeting_id}?user_id={guid}`

**UI Requirements:**

Create a **Briefing Pack Page** that displays:

#### Section 1: Meeting Overview
- Meeting title
- Scheduled date and time
- Participant list
- Meeting platform (Zoom, Teams, Meet)

#### Section 2: Previous Meetings (Historical Context)
Display table of relevant past meetings:
```
| Date | Title | Summary | Open Actions |
|------|-------|---------|--------------|
| Jan 15 | Q4 Review | Discussed goals... | 3 |
```

**Features:**
- Click to expand full executive summary
- Link to full meeting transcript
- Highlight shared participants

#### Section 3: Open Action Items
Display actionable task list:
```
☐ Review budget proposal
  Assignee: John Doe
  Due: Feb 10, 2026
  Status: Overdue (show in red)
  From: Q4 Planning Meeting (Jan 15)
```

**Features:**
- Color-coded by priority (high=red, medium=orange, low=gray)
- Overdue items highlighted
- Filter by assignee
- Mark as complete (future feature)

#### Section 4: Pending Decisions
Display decisions requiring follow-up:
```
⚠️ Approve Q1 marketing budget
   Context: Requires executive approval
   From: Q4 Planning Meeting (Jan 15)
   Mentioned: 2 times
```

**Features:**
- Click to see full context
- Link to original meeting
- Mark as resolved (future feature)

#### Section 5: AI-Generated Agenda
Display smart agenda suggestions:
```
📋 Suggested Agenda

1. Review previous action items
2. Discuss Q1 planning
3. Budget approval decision
4. Team updates and blockers
5. Next steps and assignments
```

**Features:**
- Editable agenda (save to meeting notes)
- Reorder agenda items (drag-and-drop)
- Add/remove items
- Export as checklist

#### Section 6: Smart Scheduling Analysis
Display scheduling recommendations:
```
⏰ Smart Scheduling Insights

✓ Optimal meeting time (14:00 typical for this group)
📊 Average meeting duration: 45 minutes
👥 2 participants from previous meetings
💡 This group typically meets mid-afternoon

Recommendation: Good meeting time based on historical patterns
```

**Design Notes:**
- Clean, scannable layout
- Mobile-responsive
- Print-friendly version
- Export as PDF option

---

#### 2.2 AI Agenda Suggestion Button

**Backend Endpoint:** `POST /prep/agenda-suggest`

**UI Requirements:**

Add **"Suggest Agenda"** button to:
- Meeting creation form
- Meeting details page
- Pre-meeting preparation screen

**Flow:**
1. User clicks "Suggest Agenda"
2. Show loading spinner: "Analyzing historical meetings..."
3. Display AI-generated agenda in modal/panel
4. Allow user to:
   - Accept all suggestions
   - Edit individual items
   - Reject and regenerate
   - Save to meeting notes

**Request Body:**
```json
{
  "user_id": "guid",
  "participants": ["user1@example.com", "user2@example.com"],
  "meeting_context": {
    "title": "Q1 Planning Meeting",
    "description": "Strategic planning session",
    "duration_minutes": 60
  }
}
```

**Response Display:**
```
🤖 AI Agenda Suggestions

Based on 5 previous meetings with these participants:
- 3 open action items
- 2 pending decisions

Suggested Agenda:
1. Review previous meeting action items
2. Discuss Q1 strategic goals
3. Budget approval and allocation
4. Team updates and resource planning
5. Next steps and action items

[Accept All] [Edit] [Regenerate]
```

---

#### 2.3 Meeting Prep Settings Panel
Add to user settings page:
```
Meeting Preparation
━━━━━━━━━━━━━━━━━━━━━━
☑ Enable meeting preparation briefings
☑ Send briefing packs 24 hours before meetings
☑ Include historical context from previous meetings
☑ Auto-generate AI agenda suggestions
☑ Email notifications for briefing packs

[Save Settings]
```

---

## 📦 Phase 2 Features (Enhanced) - Just Deployed

### Extension 1: Pre-Meeting Questionnaire System 📝

**What it does:** Extends Meeting Preparation Agent to collect participant input BEFORE meetings with AI aggregation.

**Backend Status:** ✅ Fully deployed and operational
- Create custom questionnaires per meeting
- Anonymous submission by participants
- AI aggregates responses at 50%+ threshold
- Includes in briefing pack

**Frontend UI Needed:**

#### 3.1 Questionnaire Creator (Meeting Organizer)

#### 3.1 Questionnaire Creator (Meeting Organizer)

**Backend Endpoint:** `POST /prep/questionnaire/{meeting_id}`

**UI Requirements:**

Add **"Create Questionnaire"** button on meeting details page (for organizers only).

**Questionnaire Builder Form:**
```
📝 Create Pre-Meeting Questionnaire

Meeting: Q1 Planning Review
Scheduled: Feb 5, 2026 at 2:00 PM

Questions (3-5 recommended):

Question 1
┌─────────────────────────────────────────┐
│ What are your top 3 priorities?         │
└─────────────────────────────────────────┘
Type: Text [v]
[Remove Question]

[+ Add Question]

Participants (5):
☑ alice@example.com
☑ bob@example.com
☑ carol@example.com
☑ david@example.com
☑ eve@example.com

[Cancel] [Create & Send Invitations]
```

**Features:**
- Dynamic question adding/removal
- Question type selector: Text, Multiple Choice (future)
- Preview questionnaire before sending
- Participant selection (checkboxes)
- Confirmation: "Email invitations will be sent to 5 participants"

**Request Body:**
```json
{
  "user_id": "organizer@example.com",
  "questions": [
    {
      "question_id": "q1",
      "question_text": "What are your top 3 priorities for this meeting?",
      "question_type": "text"
    },
    {
      "question_id": "q2",
      "question_text": "Are there any blockers we should address?",
      "question_type": "text"
    }
  ]
}
```

**Success Response:**
```
✅ Questionnaire Created!

Invitations sent to 5 participants
Unique URL: https://app.webuildyourai.ai/questionnaire/{meeting_id}

Responses: 0/5 (0%)
You'll be notified when 50%+ respond

[View Responses] [Close]
```

---

#### 3.2 Questionnaire Response Form (Participants)

**Backend Endpoint:** `POST /prep/questionnaire/{meeting_id}/respond`

**UI Requirements:**

Create **public questionnaire response page** at:
`/questionnaire/{meeting_id}`

**No authentication required** (anonymous submission by email).

**Form Layout:**
```
📋 Pre-Meeting Questionnaire

Meeting: Q1 Planning Review
Organizer: John Doe
Date: Feb 5, 2026 at 2:00 PM

Please share your input before the meeting:

Your Email *
┌─────────────────────────────────────────┐
│ participant@example.com                  │
└─────────────────────────────────────────┘

Question 1: What are your top 3 priorities for this meeting?
┌─────────────────────────────────────────┐
│                                          │
│                                          │
│                                          │
└─────────────────────────────────────────┘

Question 2: Are there any blockers we should address?
┌─────────────────────────────────────────┐
│                                          │
│                                          │
└─────────────────────────────────────────┘

[Submit Responses]

💡 Your responses will help the organizer prepare a focused agenda
```

**Features:**
- Clean, distraction-free form
- Email validation
- Character counter for text fields
- Duplicate submission prevention
- Mobile-optimized

**Request Body:**
```json
{
  "participant_email": "participant@example.com",
  "responses": {
    "q1": "Budget review, Q1 planning, team allocation",
    "q2": "Need clarity on Q1 budget allocation"
  }
}
```

**Success Response:**
```
✅ Thank you for your response!

Your input has been submitted successfully.
The meeting organizer will review all responses before the meeting.

[Close]
```

**Duplicate Submission:**
```
ℹ️ Already Submitted

You've already submitted responses for this meeting.
If you need to make changes, contact the meeting organizer.

[Close]
```

---

#### 3.3 Questionnaire Results Dashboard (Organizer)

**Backend Endpoint:** `GET /prep/questionnaire/{meeting_id}?user_id={guid}`

**UI Requirements:**

Add **"View Questionnaire Responses"** section to meeting details page.

**Dashboard Layout:**
```
📊 Questionnaire Responses

Response Rate: 3/5 (60%) ✅
Last Response: 30 minutes ago

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AI-Generated Brief (Available at 50%+ responses)

Key Themes:
• Budget review is top priority for most participants
• Concerns about Q1 timeline and resource allocation
• Two participants mentioned design dependencies

Action Items Mentioned:
• Review Q4 budget variance
• Finalize Q1 headcount plan
• Resolve design mockup delays

Recommendations:
• Prioritize budget discussion first
• Allocate extra time for resource planning
• Prepare Q4 variance report in advance
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Individual Responses:

▼ alice@example.com (Submitted: 2 hours ago)
  Q1: Budget review, Q1 planning, team allocation
  Q2: Need clarity on Q1 budget allocation

▼ bob@example.com (Submitted: 1 hour ago)
  Q1: Resource planning, design dependencies
  Q2: Waiting on design mockups

▼ carol@example.com (Submitted: 30 min ago)
  Q1: Q1 roadmap, hiring pipeline
  Q2: None

⏳ Pending Responses:
• david@example.com
• eve@example.com

[Resend Invitations] [Export Responses] [Close Questionnaire]
```

**Features:**
- Real-time response count
- AI brief shown when 50%+ responses received
- Expandable individual responses
- Resend invitation to non-responders
- Export as CSV/PDF
- Close questionnaire (stop accepting responses)

---

---

### Extension 2: Advanced Smart Scheduling Analysis 🌍⏰

**What it does:** Extends Meeting Preparation Agent with comprehensive 5-dimensional scheduling analysis.

**Backend Status:** ✅ Fully deployed and operational
- Timezone optimization
- Workload balancing
- Meeting fatigue detection
- Conflict detection
- Historical pattern analysis

**Frontend UI Needed:**

#### 4.1 Smart Scheduling Analysis Display

**Backend:** Included in briefing pack response

**UI Requirements:**

Add **"Smart Scheduling"** section to briefing pack page.

**Display 5-Dimensional Analysis:**

#### 4.1 Timezone Analysis
```
🌍 Timezone Considerations

Participant Distribution:
• PST (Pacific): 2 participants
• EST (Eastern): 2 participants
• CET (Central European): 1 participant

Current Meeting Time: 2:00 PM EST
• 11:00 AM PST ⚠️ Early for West Coast
• 2:00 PM EST ✓ Optimal
• 8:00 PM CET ⚠️ Late evening

Recommendation: Consider 12:00 PM EST for better global coverage
```

#### 4.2 Workload Analysis
```
📊 Meeting Density Analysis

Week of Feb 3-7:
Mon: ████████ 8 meetings (Overloaded!)
Tue: ████ 4 meetings
Wed: ██ 2 meetings ✓ (Your meeting)
Thu: █████ 5 meetings
Fri: ███ 3 meetings

Recommendation: Wednesday is optimal for focused discussion
```

#### 4.3 Fatigue Detection
```
💤 Meeting Fatigue Risk

Your Schedule on Feb 5:
9:00-10:00   Team Standup
10:00-11:00  Client Call
11:00-12:00  [30 min break]
12:00-1:00   [Lunch]
2:00-3:00    Q1 Planning (This Meeting) ⚠️
3:00-4:00    Budget Review (Back-to-back!)

⚠️ Back-to-back meetings detected
Recommendation: Add 15-minute buffer after this meeting
```

#### 4.4 Conflict Detection
```
⚠️ Scheduling Conflicts

Potential Overlaps:
• Bob's calendar shows "Tentative" at 2:00 PM
• Carol has overlapping event: "Customer Demo" (2:00-2:30)

Recommendation: Confirm availability before meeting starts
```

#### 4.5 Historical Patterns
```
📈 Historical Meeting Patterns (Last 90 days)

This Participant Group:
• Typical meeting time: 2:00-3:00 PM EST
• Average duration: 45 minutes
• Meeting frequency: 2x per month
• Best engagement: Tuesday/Wednesday afternoons

✓ Your scheduled time matches historical patterns
```

**Design Notes:**
- Visual charts and graphs for workload/patterns
- Color-coded warnings (red=high, orange=medium, green=good)
- Collapsible sections for cleaner view
- Export scheduling report option

---

## 🎨 Design System Guidelines

### Color Palette
- **Primary:** Blue (#0066CC) - Action buttons, links
- **Success:** Green (#00C853) - Completed items, positive feedback
- **Warning:** Orange (#FF9800) - Medium priority, needs attention
- **Error:** Red (#D32F2F) - High priority, overdue, conflicts
- **Neutral:** Gray (#757575) - Borders, secondary text

### Typography
- **Headings:** Bold, 18-24px
- **Body:** Regular, 14-16px
- **Labels:** Semibold, 12-14px
- **Metadata:** Light gray, 12px

### Components
- **Cards:** White background, subtle shadow, 8px border radius
- **Buttons:** Rounded, 8px padding, hover states
- **Forms:** Clean inputs, clear labels, inline validation
- **Tables:** Alternating row colors, sortable headers
- **Modals:** Centered, blur background, smooth animations

### Icons
- Use consistent icon library (Material Icons, Heroicons, or Lucide)
- Emoji for quick visual cues (✓, ⚠️, 📊, 🤖, etc.)

---

## 🔐 Authentication & Authorization

### User Roles
1. **Meeting Organizer** (Owner)
   - Create questionnaires
   - View all responses
   - View briefing pack
   - Generate AI agenda

2. **Meeting Participant**
   - Submit questionnaire responses (anonymous)
   - View own responses only
   - View briefing pack (if shared)

### Authorization Checks
- All authenticated endpoints require `user_id` parameter
- Verify user is owner or participant before showing sensitive data
- Questionnaire submission is anonymous (no auth required)

---

## 📱 Responsive Design

### Mobile Breakpoints
- **Desktop:** 1024px+
- **Tablet:** 768px - 1023px
- **Mobile:** < 768px

### Mobile Optimizations
- Stack sections vertically
- Collapsible sections for better scrolling
- Touch-friendly buttons (44px min height)
- Simplified tables (show key columns only)
- Bottom sheet modals instead of centered modals

---

## 🚀 Integration Points

### API Configuration
```typescript
const API_BASE_URL = process.env.REACT_APP_API_URL ||
  'https://sandbox-recall-uksouth.azurewebsites.net/api'

const API_ENDPOINTS = {
  // Phase 1
  getBriefingPack: (meetingId: string) =>
    `${API_BASE_URL}/prep/briefing/${meetingId}`,
  suggestAgenda: () =>
    `${API_BASE_URL}/prep/agenda-suggest`,

  // Phase 2
  createQuestionnaire: (meetingId: string) =>
    `${API_BASE_URL}/prep/questionnaire/${meetingId}`,
  submitQuestionnaireResponse: (meetingId: string) =>
    `${API_BASE_URL}/prep/questionnaire/${meetingId}/respond`,
  getQuestionnaire: (meetingId: string) =>
    `${API_BASE_URL}/prep/questionnaire/${meetingId}`,
}
```

### Authentication Headers
```typescript
const headers = {
  'Content-Type': 'application/json',
  'x-functions-key': process.env.REACT_APP_FUNCTION_KEY, // If required
}
```

### Error Handling
```typescript
try {
  const response = await fetch(url, options)
  if (!response.ok) {
    throw new Error(`API Error: ${response.status}`)
  }
  const data = await response.json()
  return data
} catch (error) {
  // Show user-friendly error message
  toast.error('Failed to load briefing pack. Please try again.')
  console.error(error)
}
```

---

## 📊 State Management Recommendations

### Key State Objects
```typescript
// Briefing Pack State
interface BriefingPackState {
  meetingId: string
  briefingPack: BriefingPack | null
  loading: boolean
  error: string | null
}

// Questionnaire State
interface QuestionnaireState {
  meetingId: string
  questions: Question[]
  responses: Response[]
  responseRate: number
  aggregatedBrief: string | null
  loading: boolean
  error: string | null
}

// Agenda Suggestion State
interface AgendaState {
  suggestedItems: string[]
  loading: boolean
  error: string | null
}
```

---

## 🧪 Testing Requirements

### Unit Tests
- Component rendering
- Form validation
- API error handling
- State management

### Integration Tests
- Full questionnaire creation flow
- Briefing pack data display
- Agenda suggestion acceptance

### E2E Tests (Playwright)
```typescript
test('organizer can create questionnaire', async ({ page }) => {
  await page.goto('/meetings/test_123')
  await page.click('button:has-text("Create Questionnaire")')
  await page.fill('textarea[name="question_1"]', 'What are your priorities?')
  await page.click('button:has-text("Create & Send")')
  await expect(page.locator('text=Questionnaire Created')).toBeVisible()
})

test('participant can submit responses', async ({ page }) => {
  await page.goto('/questionnaire/test_123')
  await page.fill('input[name="email"]', 'test@example.com')
  await page.fill('textarea[name="q1"]', 'My top priority is budget')
  await page.click('button:has-text("Submit")')
  await expect(page.locator('text=Thank you')).toBeVisible()
})
```

---

## 📋 Implementation Checklist

### Phase 1 - Agent 1: Post-Meeting Email Agent (Priority 3)
- [ ] Email settings panel
  - [ ] Enable/disable toggle
  - [ ] Personalization options
  - [ ] Participant selection
- [ ] Email history viewer (optional)
  - [ ] Delivery status
  - [ ] Resend failed emails
  - [ ] Preview sent emails

### Phase 1 - Agent 2: Meeting Preparation Agent (Priority 1)
- [ ] Briefing Pack Viewer page
  - [ ] Meeting overview section
  - [ ] Previous meetings table
  - [ ] Open action items list
  - [ ] Pending decisions list
  - [ ] AI-generated agenda display
  - [ ] Smart scheduling insights
- [ ] AI Agenda Suggestion button
  - [ ] Trigger from meeting details
  - [ ] Loading state
  - [ ] Results modal
  - [ ] Accept/edit functionality

- [ ] Meeting prep settings panel
  - [ ] Enable/disable briefing packs
  - [ ] Timing preferences
  - [ ] Historical context options

### Phase 2 - Extension 1: Questionnaire System (Priority 2)
- [ ] Questionnaire Creator form
  - [ ] Dynamic question builder
  - [ ] Participant selection
  - [ ] Send invitations
- [ ] Questionnaire Response form (public)
  - [ ] Anonymous submission
  - [ ] Email validation
  - [ ] Duplicate prevention
- [ ] Questionnaire Results Dashboard
  - [ ] Response rate display
  - [ ] AI-generated brief
  - [ ] Individual responses view
  - [ ] Export functionality
### Phase 2 - Extension 2: Smart Scheduling (Priority 2)
- [ ] Advanced Smart Scheduling Display
  - [ ] Timezone analysis visualization
  - [ ] Workload density chart
  - [ ] Fatigue risk warnings
  - [ ] Conflict detection alerts
  - [ ] Historical pattern insights

### Design & Polish
- [ ] Responsive design (mobile, tablet, desktop)
- [ ] Loading skeletons
- [ ] Error boundaries
- [ ] Empty states
- [ ] Success animations
- [ ] Print-friendly styles
- [ ] Export to PDF
- [ ] Dark mode support (optional)

---

## 🎯 Success Metrics

### User Engagement
- **Briefing Pack Views:** Track page views per meeting
- **Agenda Acceptance Rate:** % of AI suggestions accepted
- **Questionnaire Response Rate:** Target 50%+ participation
- **Time Saved:** Avg. time reduction in meeting prep

### Technical Performance
- **Page Load Time:** < 2 seconds for briefing pack
- **API Response Time:** < 500ms for agenda generation
- **Error Rate:** < 1% API failures
- **Mobile Usage:** 30%+ of questionnaire submissions on mobile

---

## 📚 Reference Documentation

**Essential Documents (START HERE):**
1. **[SPA_IMPLEMENTATION_BRIEF.md](./SPA_IMPLEMENTATION_BRIEF.md)** ⭐ - This file (UI/UX specs)
2. **[SPA_TYPESCRIPT_MODELS.ts](./SPA_TYPESCRIPT_MODELS.ts)** 🔷 - TypeScript interfaces (copy to your project)
3. **[API_QUICK_REFERENCE.md](./API_QUICK_REFERENCE.md)** 🔌 - API endpoints with curl examples

**Additional Backend Docs:**
- [PHASE_2_DEPLOYMENT.md](./PHASE_2_DEPLOYMENT.md) - Deployment details
- [README.md](./README.md) - Complete API reference
- [shared/models.py](./shared/models.py) - Python Pydantic models

**Implementation Details:**
- [PHASE_2_COMPLETION.md](./PHASE_2_COMPLETION.md) - Feature specifications
- [MEETING_PREP_AGENT.md](./documentideas/MEETING_PREP_AGENT.md) - Architecture docs

**Testing:**
- Use Postman to test API endpoints before frontend integration
- All endpoints deployed and verified in sandbox

---

## 🚢 Deployment Notes

### Environment Variables
```bash
# .env.development
REACT_APP_API_URL=https://sandbox-recall-uksouth.azurewebsites.net/api
REACT_APP_FUNCTION_KEY=your_sandbox_key

# .env.production
REACT_APP_API_URL=https://api-recall-uksouth.azurewebsites.net/api
REACT_APP_FUNCTION_KEY=your_production_key
```

### Staging Deployment
- Deploy to staging environment first
- Test all features end-to-end
- Get user feedback
- Iterate before production

### Production Deployment
- Backend already in production-ready state
- Frontend should match production standards
- Monitor Application Insights for errors
- Track user adoption metrics

---

## 🤝 Collaboration

**Questions?**
- Review backend API documentation first
- Test endpoints with Postman
- Check Application Insights logs for errors
- Reference existing meeting details page for design patterns

**Handoff:**
- All backend APIs deployed to sandbox
- Function keys available in Azure Portal
- Test data can be created via API calls
- Staging environment ready for frontend deployment

---

**Created:** 2026-02-02
**Backend Status:** ✅ Phase 1 + Phase 2 fully deployed
**Sandbox URL:** https://sandbox-recall-uksouth.azurewebsites.net/api
**Ready for Frontend Development:** YES

Good luck building! 🚀
