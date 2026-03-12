"""
Get all pending meetings for the user
"""
import json
from datetime import datetime, timezone
from shared.utils import get_cosmos_container

def main():
    user_id = "b47d4a00-08f0-45e5-a41c-28e1f4355122"

    meetings_container = get_cosmos_container("recall-meetings")

    query = f"""
    SELECT c.meeting_id, c.status, c.scheduled_start, c.meeting_title
    FROM c
    WHERE c.user_id = '{user_id}'
    AND c.status = 'pending'
    ORDER BY c.scheduled_start ASC
    """

    try:
        meetings = list(meetings_container.query_items(
            query,
            enable_cross_partition_query=True
        ))

        print("=" * 80)
        print(f"Pending meetings for {user_id}")
        print("=" * 80)

        if not meetings:
            print("No pending meetings found")
            return

        now = datetime.now(timezone.utc)

        for meeting in meetings:
            meeting_id = meeting.get("meeting_id")
            scheduled_start = meeting.get("scheduled_start")

            # Parse scheduled start
            if isinstance(scheduled_start, str):
                scheduled_start_dt = datetime.fromisoformat(scheduled_start.replace('Z', '+00:00'))
            else:
                scheduled_start_dt = scheduled_start

            hours_until_meeting = (scheduled_start_dt - now).total_seconds() / 3600

            print(f"\nMeeting ID: {meeting_id}")
            print(f"Title: {meeting.get('meeting_title', 'Untitled')}")
            print(f"Scheduled: {scheduled_start}")
            print(f"Hours until: {hours_until_meeting:.1f}")
            print(f"In 48-hour window: {'YES' if 0 <= hours_until_meeting <= 48 else 'NO'}")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
