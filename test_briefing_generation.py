"""
Test briefing pack generation directly
"""
import asyncio
from datetime import datetime
from shared.meeting_prep_service import MeetingPrepService
from shared.utils import get_cosmos_container

async def main():
    meeting_id = "b47d4a00-08f0-45e5-a41c-28e1f4355122_fb96f571-4e35-4fa2-9eee-e44edcb2d593"
    user_id = "b47d4a00-08f0-45e5-a41c-28e1f4355122"

    print("=" * 80)
    print("TESTING BRIEFING PACK GENERATION")
    print("=" * 80)
    print(f"Meeting ID: {meeting_id}")
    print(f"User ID: {user_id}")

    # Get meeting details
    meetings_container = get_cosmos_container("recall-meetings")
    meeting = meetings_container.read_item(
        item=meeting_id,
        partition_key=meeting_id
    )

    scheduled_start = meeting.get("scheduled_start")
    if isinstance(scheduled_start, str):
        scheduled_start_dt = datetime.fromisoformat(scheduled_start.replace('Z', '+00:00'))
    else:
        scheduled_start_dt = scheduled_start

    print(f"Scheduled start: {scheduled_start_dt}")

    # Initialize service
    prep_service = MeetingPrepService()

    # Generate briefing pack
    print("\n[1] Generating briefing pack...")
    try:
        briefing_content = await prep_service.generate_briefing_pack(
            meeting_id=meeting_id,
            user_id=user_id,
            participants=[user_id],
            scheduled_start=scheduled_start_dt
        )

        print("[OK] Briefing pack generated successfully!")
        print(f"\nPrevious meetings found: {len(briefing_content.previous_meetings)}")

        if briefing_content.previous_meetings:
            for i, prev_meeting in enumerate(briefing_content.previous_meetings, 1):
                print(f"\n  Meeting {i}:")
                print(f"    - Title: {prev_meeting.get('title', 'N/A')}")
                print(f"    - Date: {prev_meeting.get('date', 'N/A')}")
                print(f"    - Executive summary: {prev_meeting.get('executive_summary', 'N/A')[:100]}...")
        else:
            print("\n  [WARNING] No previous meetings found!")

        print(f"\nOpen action items: {len(briefing_content.open_action_items)}")
        print(f"Pending decisions: {len(briefing_content.pending_decisions)}")

    except Exception as e:
        print(f"[ERROR] Failed to generate briefing pack: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
