"""
Check if new briefing pack was generated
"""
from shared.utils import get_cosmos_container

def main():
    meeting_id = "b47d4a00-08f0-45e5-a41c-28e1f4355122_fb96f571-4e35-4fa2-9eee-e44edcb2d593"
    prep_id = f"prep_{meeting_id}"

    prep_container = get_cosmos_container("recall-meeting-prep")

    try:
        prep_record = prep_container.read_item(
            item=prep_id,
            partition_key=meeting_id
        )

        generated_at = prep_record.get("briefing_pack", {}).get("generated_at")
        content = prep_record.get("briefing_pack", {}).get("content", {})

        previous_meetings = content.get("previous_meetings", [])
        open_action_items = content.get("open_action_items", [])
        pending_decisions = content.get("pending_decisions", [])

        print("=" * 80)
        print("NEW BRIEFING PACK STATUS")
        print("=" * 80)
        print(f"Generated at: {generated_at}")
        print(f"Previous meetings: {len(previous_meetings)}")
        print(f"Open action items: {len(open_action_items)}")
        print(f"Pending decisions: {len(pending_decisions)}")
        print("=" * 80)

        if len(previous_meetings) > 0:
            print("\nSUCCESS! Previous meetings are now showing:")
            for i, meeting in enumerate(previous_meetings[:3], 1):
                print(f"\n  {i}. {meeting.get('title', 'Untitled')}")
                print(f"     Date: {meeting.get('date', 'N/A')}")
                print(f"     Summary: {meeting.get('executive_summary', 'N/A')[:80]}...")
        else:
            print("\nWARNING: Still showing 0 previous meetings")
            print("The fix may not have been applied yet")

    except Exception as e:
        if "not found" in str(e).lower():
            print("Briefing pack not generated yet - API call may still be in progress")
        else:
            print(f"Error: {e}")

if __name__ == "__main__":
    main()
