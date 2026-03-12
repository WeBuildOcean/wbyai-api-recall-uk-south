"""
Delete cached briefing pack to force regeneration
"""
from shared.utils import get_cosmos_container

def main():
    meeting_id = "b47d4a00-08f0-45e5-a41c-28e1f4355122_fb96f571-4e35-4fa2-9eee-e44edcb2d593"
    prep_id = f"prep_{meeting_id}"

    print("=" * 80)
    print("DELETING CACHED BRIEFING PACK")
    print("=" * 80)
    print(f"Meeting ID: {meeting_id}")
    print(f"Prep ID: {prep_id}")

    prep_container = get_cosmos_container("recall-meeting-prep")

    try:
        # Try to read it first
        prep_record = prep_container.read_item(
            item=prep_id,
            partition_key=meeting_id
        )

        generated_at = prep_record.get("briefing_pack", {}).get("generated_at")
        print(f"\n[FOUND] Cached briefing pack generated at: {generated_at}")

        # Delete it
        prep_container.delete_item(
            item=prep_id,
            partition_key=meeting_id
        )
        print("[OK] Deleted cached briefing pack")
        print("\n" + "=" * 80)
        print("SUCCESS - Next API call will generate fresh briefing pack with fix")
        print("User should refresh the SPA now")
        print("=" * 80)

    except Exception as e:
        if "not found" in str(e).lower() or "does not exist" in str(e).lower():
            print("[INFO] No cached briefing pack found (already deleted or never existed)")
        else:
            print(f"[ERROR] {e}")

if __name__ == "__main__":
    main()
