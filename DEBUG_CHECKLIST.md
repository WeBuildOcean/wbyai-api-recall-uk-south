# Debugging: No Meetings Showing in SPA

## Tell Your SPA Agent to Check:

### 1. Network Tab Check (MOST IMPORTANT)

Open DevTools → Network Tab:

```
Look for the API call:
- URL: /recall/meetings?user_id=...&status=scheduled
- Method: GET
- Status Code: ???

Questions:
1. Is the request being made?
2. What's the status code? (200, 404, 500?)
3. What's the response body?
4. Are there any CORS errors?
```

### 2. Check Response Data

If status is 200, check the response:

```json
// Expected format:
{
  "meetings": [
    {
      "meeting_id": "...",
      "status": "scheduled",
      "scheduled_start": "2026-02-03T...",
      // ... more fields
    }
  ],
  "count": 1
}
```

**Key Questions:**
- Is `meetings` array empty `[]`?
- Is the response format different?
- Are there any meetings with `status: "scheduled"`?

### 3. Console Errors

Check Console tab for:
- "Failed to load upcoming meetings: ..."
- Any JavaScript errors
- API base URL - is it correct?

---

## Most Likely Issues:

### Issue #1: No Scheduled Meetings in Database ⚠️

**Check:** Does the user actually have meetings with `status="scheduled"` in Cosmos DB?

**Fix:** Create a test meeting via the API:
```bash
curl -X POST "https://sandbox-recall-uksouth.azurewebsites.net/api/recall/bot" \
  -H "Content-Type: application/json" \
  -d '{
    "user_email": "your_email@example.com",
    "meeting_url": "https://zoom.us/j/123456789",
    "meeting_platform": "zoom",
    "join_at": "2026-02-04T15:00:00Z"
  }'
```

### Issue #2: Wrong user_id

**Check:** Is the `user_id` parameter correct?
- Should be the user's email or GUID
- Must match what's in Cosmos DB

### Issue #3: API Base URL Wrong

**Check:** What's the API base URL in the SPA?
- Should be: `https://sandbox-recall-uksouth.azurewebsites.net/api`
- NOT: `https://app.webuildyourai.ai/recall`

### Issue #4: Empty Response

**Check:** API returns 200 but empty array?
```json
{
  "meetings": [],
  "count": 0
}
```

This means:
- No meetings exist with status="scheduled" for this user
- OR user_id doesn't match

---

## Quick Test

Run this in your browser console while on the SPA page:

```javascript
// Check what the API is actually returning
fetch('https://sandbox-recall-uksouth.azurewebsites.net/api/recall/meetings?user_id=YOUR_EMAIL&status=scheduled')
  .then(r => r.json())
  .then(data => console.log('API Response:', data))
  .catch(err => console.error('API Error:', err))
```

Replace `YOUR_EMAIL` with your actual user email.

**This will show you exactly what the backend is returning.**

---

## Tell Me:

1. What does the Network tab show for the `/recall/meetings` request?
2. What's the response body?
3. What's the status code?
4. Do you see the API call being made at all?
