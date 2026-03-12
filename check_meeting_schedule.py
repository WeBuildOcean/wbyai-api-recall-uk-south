"""
Check meeting schedule to see if it's in the 0-48 hour window
"""
from datetime import datetime, timezone
from shared.utils import get_cosmos_container

def main():
    meeting_id = "7f18a33b-b657-4845-8101-64b8bcfd2eb3"

    meetings_container = get_cosmos_container("recall-meetings")

    try:
        meeting = meetings_container.read_item(
            item=meeting_id,
            partition_key=meeting_id
        )

        scheduled_start = meeting.get("scheduled_start")
        print("=" * 80)
        print(f"Meeting ID: {meeting_id}")
        print(f"Status: {meeting.get('status')}")
        print(f"Scheduled start: {scheduled_start}")

        # Parse scheduled start
        if isinstance(scheduled_start, str):
            scheduled_start_dt = datetime.fromisoformat(scheduled_start.replace('Z', '+00:00'))
        else:
            scheduled_start_dt = scheduled_start

        now = datetime.now(timezone.utc)
        hours_until_meeting = (scheduled_start_dt - now).total_seconds() / 3600

        print(f"Current time (UTC): {now.isoformat()}")
        print(f"Hours until meeting: {hours_until_meeting:.1f}")
        print("=" * 80)

        if hours_until_meeting < 0:
            print("ISSUE: Meeting has already passed!")
        elif hours_until_meeting > 48:
            print(f"ISSUE: Meeting is {hours_until_meeting:.1f} hours away (outside 48-hour window)")
        else:
            print("OK: Meeting is within 0-48 hour window")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
