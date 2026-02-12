"""
Action Item Status Service
Orchestrates the full email intelligence pipeline:
1. Load open action items from extractions
2. Fetch participant emails via Graph API
3. Run AI completion detection agent
4. Store results in recall-action-item-status container
"""

import hashlib
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone, timedelta

from shared.utils import get_cosmos_container
from shared.email_reader_service import EmailReaderService
from shared.action_item_completion_agent import run_completion_detection
from shared.models import ActionItemStatusRecord

logger = logging.getLogger(__name__)

STALENESS_THRESHOLD_HOURS = 6
MAX_MEETINGS_PER_USER = 10
MAX_EMAILS_PER_MEETING = 50


def _task_hash(task: str, assignee: str) -> str:
    """Generate a stable hash for an action item based on task text and assignee."""
    content = f"{task.strip().lower()}|{assignee.strip().lower()}"
    return hashlib.sha256(content.encode()).hexdigest()[:12]


class ActionItemStatusService:
    """Orchestrates action item completion detection via email intelligence"""

    def __init__(self):
        self._email_reader = EmailReaderService()

    async def scan_and_update_action_items(
        self,
        user_id: str,
        meeting_id: str
    ) -> List[Dict[str, Any]]:
        """
        Full pipeline: load action items, fetch emails, run AI, store results.

        Args:
            user_id: User's email address
            meeting_id: Meeting ID to scan action items for

        Returns:
            List of action item status assessments
        """
        logger.info(f"[STATUS-SERVICE] Starting scan for meeting {meeting_id}, user {user_id}")

        # Check staleness to prevent excessive scanning
        existing_statuses = await self.get_action_item_statuses(meeting_id)
        if existing_statuses:
            last_scan = existing_statuses[0].get("last_scanned_at")
            if not self._should_rescan(last_scan):
                logger.info(f"[STATUS-SERVICE] Meeting {meeting_id} recently scanned, returning cached")
                return existing_statuses

        # 1. Load open action items from extraction
        action_items = await self._load_action_items(meeting_id)
        if not action_items:
            logger.info(f"[STATUS-SERVICE] No action items found for meeting {meeting_id}")
            return []

        # 2. Get participant emails from extraction/meeting record
        participant_emails = await self._get_participant_emails(meeting_id, user_id)

        # 3. Determine lookback date (meeting date or 30 days ago)
        meeting_date = await self._get_meeting_date(meeting_id)
        since_date = meeting_date if meeting_date else (
            datetime.now(timezone.utc) - timedelta(days=30)
        )

        # 4. Fetch emails via Graph API
        email_snippets = await self._email_reader.fetch_emails_for_participants(
            user_id=user_id,
            participant_emails=participant_emails,
            since_date=since_date,
            max_results=MAX_EMAILS_PER_MEETING
        )

        logger.info(
            f"[STATUS-SERVICE] Found {len(email_snippets)} emails for "
            f"{len(action_items)} action items"
        )

        # 5. Run AI completion detection
        detection_result = await run_completion_detection(
            action_items=action_items,
            email_snippets=email_snippets
        )

        # 6. Store results in Cosmos DB
        stored_statuses = await self._store_assessments(
            user_id=user_id,
            meeting_id=meeting_id,
            assessments=detection_result.assessments
        )

        logger.info(
            f"[STATUS-SERVICE] Scan complete for meeting {meeting_id}: "
            f"{len(stored_statuses)} statuses updated"
        )

        return stored_statuses

    async def get_action_item_statuses(
        self,
        meeting_id: str
    ) -> List[Dict[str, Any]]:
        """
        Read stored action item statuses for a meeting.

        Args:
            meeting_id: Meeting ID to get statuses for

        Returns:
            List of status records
        """
        try:
            status_container = get_cosmos_container("recall-action-item-status")
            items = list(status_container.query_items(
                query="SELECT * FROM c WHERE c.meeting_id = @mid",
                parameters=[{"name": "@mid", "value": meeting_id}],
                enable_cross_partition_query=True
            ))
            return items
        except Exception as e:
            logger.error(f"[STATUS-SERVICE] Failed to read statuses for {meeting_id}: {e}")
            return []

    async def bulk_scan_for_user(self, user_id: str) -> Dict[str, Any]:
        """
        Scan all meetings with open action items for a user (last 30 days).

        Args:
            user_id: User's email address

        Returns:
            Summary dict with scan results
        """
        logger.info(f"[STATUS-SERVICE] Starting bulk scan for user {user_id}")

        meetings_with_items = await self._find_meetings_with_open_items(user_id)
        meetings_with_items = meetings_with_items[:MAX_MEETINGS_PER_USER]

        scanned = 0
        errors = 0
        skipped = 0

        for meeting_info in meetings_with_items:
            meeting_id = meeting_info.get("meeting_id")

            try:
                # Check staleness
                if not self._should_rescan(meeting_info.get("last_scanned_at")):
                    skipped += 1
                    continue

                await self.scan_and_update_action_items(user_id, meeting_id)
                scanned += 1

            except Exception as e:
                logger.error(
                    f"[STATUS-SERVICE] Failed to scan meeting {meeting_id}: {e}",
                    exc_info=True
                )
                errors += 1

        summary = {
            "user_id": user_id,
            "meetings_found": len(meetings_with_items),
            "scanned": scanned,
            "skipped": skipped,
            "errors": errors,
            "scanned_at": datetime.now(timezone.utc).isoformat()
        }

        logger.info(f"[STATUS-SERVICE] Bulk scan complete: {summary}")
        return summary

    def _should_rescan(self, last_scanned_at: Optional[str]) -> bool:
        """Check if a meeting's action items need rescanning (6-hour staleness)."""
        if not last_scanned_at:
            return True

        try:
            last_scan = datetime.fromisoformat(
                last_scanned_at.replace("Z", "+00:00")
            )
            threshold = datetime.now(timezone.utc) - timedelta(
                hours=STALENESS_THRESHOLD_HOURS
            )
            return last_scan < threshold
        except Exception:
            return True

    async def _load_action_items(
        self,
        meeting_id: str
    ) -> List[Dict[str, Any]]:
        """Load action items from extraction results for a meeting."""
        try:
            extractions_container = get_cosmos_container("recall-extractions")
            extraction = extractions_container.read_item(
                item=f"extraction_{meeting_id}",
                partition_key=meeting_id
            )

            raw_items = (
                extraction
                .get("extraction_results", {})
                .get("actions", {})
                .get("action_items", [])
            )

            return [
                {
                    "task": item.get("task", ""),
                    "assignee": item.get("assignee", "Unassigned"),
                    "due_date": item.get("due_date"),
                    "priority": item.get("priority", "medium"),
                    "from_meeting_id": meeting_id,
                    "from_meeting_date": extraction.get("created_at", "")
                }
                for item in raw_items
            ]
        except Exception as e:
            logger.debug(f"[STATUS-SERVICE] No extraction found for {meeting_id}: {e}")
            return []

    async def _get_participant_emails(
        self,
        meeting_id: str,
        user_id: str
    ) -> List[str]:
        """Get participant email list from meeting/extraction records."""
        emails = {user_id}

        try:
            meetings_container = get_cosmos_container("recall-meetings")
            meeting = meetings_container.read_item(
                item=meeting_id,
                partition_key=meeting_id
            )
            for p in meeting.get("participants", []):
                if p:
                    emails.add(p)
        except Exception:
            pass

        try:
            extractions_container = get_cosmos_container("recall-extractions")
            extraction = extractions_container.read_item(
                item=f"extraction_{meeting_id}",
                partition_key=meeting_id
            )
            participants_data = (
                extraction
                .get("extraction_results", {})
                .get("metadata", {})
                .get("participants", [])
            )
            for p in participants_data:
                if isinstance(p, str) and "@" in p:
                    emails.add(p)
                elif isinstance(p, dict) and p.get("email"):
                    emails.add(p["email"])
        except Exception:
            pass

        return list(emails)

    async def _get_meeting_date(
        self,
        meeting_id: str
    ) -> Optional[datetime]:
        """Get the scheduled start date of a meeting."""
        try:
            meetings_container = get_cosmos_container("recall-meetings")
            meeting = meetings_container.read_item(
                item=meeting_id,
                partition_key=meeting_id
            )
            start = meeting.get("scheduled_start")
            if isinstance(start, str):
                return datetime.fromisoformat(start.replace("Z", "+00:00"))
            return start
        except Exception:
            return None

    async def _find_meetings_with_open_items(
        self,
        user_id: str
    ) -> List[Dict[str, Any]]:
        """Find completed meetings from the last 30 days that have action items."""
        try:
            meetings_container = get_cosmos_container("recall-meetings")
            cutoff = (
                datetime.now(timezone.utc) - timedelta(days=30)
            ).isoformat()

            meetings = list(meetings_container.query_items(
                query="""
                SELECT c.meeting_id, c.scheduled_start
                FROM c
                WHERE c.user_id = @uid
                AND c.status = 'completed'
                AND c.scheduled_start >= @cutoff
                ORDER BY c.scheduled_start DESC
                """,
                parameters=[
                    {"name": "@uid", "value": user_id},
                    {"name": "@cutoff", "value": cutoff}
                ],
                enable_cross_partition_query=True
            ))

            # Filter to only meetings that have action items in extractions
            results = []
            extractions_container = get_cosmos_container("recall-extractions")

            for meeting in meetings:
                mid = meeting.get("meeting_id")
                try:
                    extraction = extractions_container.read_item(
                        item=f"extraction_{mid}",
                        partition_key=mid
                    )
                    items = (
                        extraction
                        .get("extraction_results", {})
                        .get("actions", {})
                        .get("action_items", [])
                    )
                    if items:
                        # Check last scan time
                        last_scanned = await self._get_last_scan_time(mid)
                        results.append({
                            "meeting_id": mid,
                            "scheduled_start": meeting.get("scheduled_start"),
                            "action_item_count": len(items),
                            "last_scanned_at": last_scanned
                        })
                except Exception:
                    continue

            return results

        except Exception as e:
            logger.error(f"[STATUS-SERVICE] Failed to find meetings with items: {e}")
            return []

    async def _get_last_scan_time(
        self,
        meeting_id: str
    ) -> Optional[str]:
        """Get the most recent scan timestamp for a meeting's action items."""
        try:
            status_container = get_cosmos_container("recall-action-item-status")
            items = list(status_container.query_items(
                query="""
                SELECT TOP 1 c.last_scanned_at
                FROM c
                WHERE c.meeting_id = @mid
                ORDER BY c.last_scanned_at DESC
                """,
                parameters=[{"name": "@mid", "value": meeting_id}],
                enable_cross_partition_query=True
            ))
            if items:
                return items[0].get("last_scanned_at")
            return None
        except Exception:
            return None

    async def _store_assessments(
        self,
        user_id: str,
        meeting_id: str,
        assessments: list
    ) -> List[Dict[str, Any]]:
        """Store AI assessments in recall-action-item-status container."""
        try:
            status_container = get_cosmos_container("recall-action-item-status")
            stored = []
            now = datetime.now(timezone.utc)

            for assessment in assessments:
                task_id = _task_hash(
                    assessment.action_item_task,
                    assessment.action_item_assignee
                )
                doc_id = f"status_{meeting_id}_{task_id}"

                record = {
                    "id": doc_id,
                    "meeting_id": meeting_id,
                    "user_id": user_id,
                    "action_item_task": assessment.action_item_task,
                    "action_item_assignee": assessment.action_item_assignee,
                    "status": assessment.status,
                    "confidence": assessment.confidence,
                    "evidence_summary": assessment.evidence_summary,
                    "evidence_email_subject": assessment.evidence_email_subject,
                    "evidence_date": assessment.evidence_date,
                    "last_scanned_at": now.isoformat(),
                    "updated_at": now.isoformat()
                }

                # Preserve created_at from existing record
                try:
                    existing = status_container.read_item(
                        item=doc_id,
                        partition_key=meeting_id
                    )
                    record["created_at"] = existing.get(
                        "created_at", now.isoformat()
                    )
                except Exception:
                    record["created_at"] = now.isoformat()

                status_container.upsert_item(record)
                stored.append(record)

            return stored

        except Exception as e:
            logger.error(
                f"[STATUS-SERVICE] Failed to store assessments for {meeting_id}: {e}",
                exc_info=True
            )
            return []
