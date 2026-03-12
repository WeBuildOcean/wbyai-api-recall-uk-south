"""
Check the actual content of the extraction for the completed meeting
"""
import json
from shared.utils import get_cosmos_container

def main():
    completed_meeting_id = "4558ee9c-7514-4413-a86b-760a0bb1f63e"

    extractions_container = get_cosmos_container("recall-extractions")

    try:
        extraction = extractions_container.read_item(
            item=f"extraction_{completed_meeting_id}",
            partition_key=completed_meeting_id
        )

        print("=" * 80)
        print("EXTRACTION RECORD CONTENT")
        print("=" * 80)
        print(json.dumps(extraction, indent=2, default=str))

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
