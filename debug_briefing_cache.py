"""
Debug script to check extraction and clear cached briefing pack
"""
import os
import sys
from shared.utils import get_cosmos_container

def main():
    print("=" * 80)
    print("BRIEFING PACK CACHE DEBUG")
    print("=" * 80)

    # Meeting IDs
    completed_meeting_id = "4558ee9c-7514-4413-a86b-760a0bb1f63e"
    pending_meeting_id = "7f18a33b-b657-4845-8101-64b8bcfd2eb3"
    user_id = "b47d4a00-08f0-45e5-a41c-28e1f4355122"

    # Get containers
    extractions_container = get_cosmos_container("recall-extractions")
    prep_container = get_cosmos_container("recall-meeting-prep")

    print("\n[1] Checking extraction for completed meeting...")
    print(f"Meeting ID: {completed_meeting_id}")

    try:
        extraction = extractions_container.read_item(
            item=f"extraction_{completed_meeting_id}",
            partition_key=completed_meeting_id
        )
        print(f"[OK] Extraction EXISTS")
        print(f"   - Executive summary length: {len(extraction.get('executive_summary', ''))}")
        print(f"   - Action items: {len(extraction.get('action_items', []))}")
        print(f"   - Decisions: {len(extraction.get('decisions', []))}")
        print(f"   - Key moments: {len(extraction.get('key_moments', []))}")
    except Exception as e:
        print(f"[ERROR] Extraction NOT FOUND: {e}")
        print("   This is the problem - no extraction means no previous meeting data!")
        return

    print("\n[2] Checking cached briefing pack...")
    prep_id = f"prep_{pending_meeting_id}"
    print(f"Prep ID: {prep_id}")

    try:
        prep_record = prep_container.read_item(
            item=prep_id,
            partition_key=pending_meeting_id
        )
        print(f"[OK] Cached briefing pack EXISTS")
        generated_at = prep_record.get("briefing_pack", {}).get("generated_at")
        print(f"   - Generated at: {generated_at}")
        print(f"   - Delivery status: {prep_record.get('briefing_pack', {}).get('delivery_status')}")

        # Check previous meetings in cached version
        previous_meetings = prep_record.get("briefing_pack", {}).get("content", {}).get("previous_meetings", [])
        print(f"   - Previous meetings in cache: {len(previous_meetings)}")

        print("\n[3] Deleting cached briefing pack to force regeneration...")
        prep_container.delete_item(
            item=prep_id,
            partition_key=pending_meeting_id
        )
        print(f"[OK] Deleted cached briefing pack")
        print("\n[ACTION] Next API call will generate fresh briefing pack with fixed logic")

    except Exception as e:
        print(f"[INFO] No cached briefing pack found: {e}")
        print("   This is fine - will generate fresh on next API call")

    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print("[OK] Completed meeting has extraction record")
    print("[OK] Cached briefing pack deleted (if existed)")
    print("[ACTION] User should refresh SPA to trigger fresh generation")
    print("[OK] Fixed code will now match by user_id and find the completed meeting")
    print("=" * 80)

if __name__ == "__main__":
    main()
