"""
Debug the _find_similar_meetings function
"""
import asyncio
from shared.utils import get_cosmos_container

async def debug_find_similar():
    user_id = "b47d4a00-08f0-45e5-a41c-28e1f4355122"
    exclude_meeting_id = "b47d4a00-08f0-45e5-a41c-28e1f4355122_fb96f571-4e35-4fa2-9eee-e44edcb2d593"

    print("=" * 80)
    print("DEBUGGING _find_similar_meetings")
    print("=" * 80)
    print(f"User ID: {user_id}")
    print(f"Exclude meeting ID: {exclude_meeting_id}")

    meetings_container = get_cosmos_container("recall-meetings")
    extractions_container = get_cosmos_container("recall-extractions")

    # Query for completed meetings (same as the function does)
    query = f"""
    SELECT c.meeting_id, c.scheduled_start, c.meeting_title, c.bot_id, c.user_id
    FROM c
    WHERE c.status = 'completed'
    AND c.user_id = '{user_id}'
    ORDER BY c.scheduled_start DESC
    OFFSET 0 LIMIT 50
    """

    print("\n[1] Querying for completed meetings...")
    print(f"Query: {query[:100]}...")

    meetings = list(meetings_container.query_items(
        query,
        enable_cross_partition_query=True
    ))

    print(f"\n[2] Found {len(meetings)} completed meetings")

    if not meetings:
        print("\n[ERROR] No completed meetings found!")
        print("This is why previous_meetings is empty.")
        return

    for i, meeting in enumerate(meetings, 1):
        meeting_id = meeting.get("meeting_id")
        print(f"\n  Meeting {i}:")
        print(f"    - Meeting ID: {meeting_id}")
        print(f"    - Title: {meeting.get('meeting_title', 'None')}")
        print(f"    - Scheduled start: {meeting.get('scheduled_start')}")
        print(f"    - User ID: {meeting.get('user_id')}")
        print(f"    - User ID matches: {meeting.get('user_id') == user_id}")

        if meeting_id == exclude_meeting_id:
            print(f"    - [SKIP] This is the meeting we're excluding")
            continue

        # Try to get extraction
        print(f"    - Fetching extraction...")
        try:
            extraction = extractions_container.read_item(
                item=f"extraction_{meeting_id}",
                partition_key=meeting_id
            )
            extraction_results = extraction.get("extraction_results", {})
            summary = extraction_results.get("summary", {})
            exec_summary = summary.get("executive_summary", "")

            print(f"    - [OK] Extraction found")
            print(f"    - Executive summary length: {len(exec_summary)}")
            print(f"    - Executive summary preview: {exec_summary[:100]}...")

        except Exception as e:
            print(f"    - [ERROR] No extraction: {e}")

    print("\n" + "=" * 80)
    print("DIAGNOSIS")
    print("=" * 80)

    if len(meetings) == 0:
        print("No completed meetings found for this user.")
        print("The user needs to have at least one completed meeting.")
    elif len(meetings) > 0:
        print(f"Found {len(meetings)} completed meeting(s), but they may not have extractions.")

if __name__ == "__main__":
    asyncio.run(debug_find_similar())
