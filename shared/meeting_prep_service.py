"""
Meeting Preparation Service
Generates comprehensive briefing packs for upcoming meetings
"""

import logging
import json
import os
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone, timedelta
from shared.utils import get_cosmos_container
from shared.models import BriefingPackContent

logger = logging.getLogger(__name__)


class MeetingPrepService:
    """Service for generating meeting preparation materials"""

    async def generate_briefing_pack(
        self,
        meeting_id: str,
        user_id: str,
        participants: List[str],
        scheduled_start: datetime
    ) -> BriefingPackContent:
        """
        Generate comprehensive briefing pack for upcoming meeting

        Args:
            meeting_id: Meeting identifier
            user_id: Primary user organizing meeting
            participants: List of participant emails
            scheduled_start: Meeting start time

        Returns:
            BriefingPackContent with historical context and suggestions
        """
        logger.info(f"[MEETING-PREP] Generating briefing pack for meeting {meeting_id} with {len(participants)} participants")

        # 1. Find previous meetings with same participant group
        previous_meetings = await self._find_similar_meetings(
            participants,
            exclude_meeting_id=meeting_id,
            limit=5
        )
        logger.info(f"[MEETING-PREP] Found {len(previous_meetings)} similar previous meetings")

        # 2. Aggregate open action items from previous meetings
        open_action_items = await self._aggregate_open_action_items(
            previous_meetings
        )
        logger.info(f"[MEETING-PREP] Aggregated {len(open_action_items)} open action items")

        # 3. Extract pending decisions
        pending_decisions = await self._extract_pending_decisions(
            previous_meetings
        )
        logger.info(f"[MEETING-PREP] Found {len(pending_decisions)} pending decisions")

        # 4. Generate AI-powered agenda suggestions
        suggested_agenda = await self._generate_suggested_agenda(
            previous_meetings,
            open_action_items,
            pending_decisions
        )
        logger.info(f"[MEETING-PREP] Generated {len(suggested_agenda)} agenda items")

        # 5. Smart scheduling analysis
        smart_scheduling = await self._analyze_smart_scheduling(
            participants,
            scheduled_start
        )

        briefing_content = BriefingPackContent(
            previous_meetings=previous_meetings,
            open_action_items=open_action_items,
            pending_decisions=pending_decisions,
            suggested_agenda=suggested_agenda,
            smart_scheduling_suggestions=smart_scheduling
        )

        logger.info(f"[MEETING-PREP] Briefing pack generated successfully for meeting {meeting_id}")

        return briefing_content

    async def _find_similar_meetings(
        self,
        participants: List[str],
        exclude_meeting_id: str,
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Find previous meetings with similar participant group

        Args:
            participants: List of participant emails
            exclude_meeting_id: Meeting to exclude from results
            limit: Maximum number of meetings to return

        Returns:
            List of similar meeting summaries
        """
        meetings_container = get_cosmos_container("recall-meetings")
        extractions_container = get_cosmos_container("recall-extractions")

        # Query for completed meetings (cross-partition)
        query = """
        SELECT c.meeting_id, c.scheduled_start, c.meeting_title, c.bot_id
        FROM c
        WHERE c.status = 'completed'
        ORDER BY c.scheduled_start DESC
        OFFSET 0 LIMIT 50
        """

        try:
            all_meetings = list(meetings_container.query_items(
                query,
                enable_cross_partition_query=True
            ))
        except Exception as e:
            logger.error(f"[MEETING-PREP] Failed to query meetings: {e}")
            return []

        # Filter by participant overlap
        similar_meetings = []
        participant_set = set(p.lower() for p in participants if p)

        for meeting in all_meetings:
            meeting_id = meeting.get("meeting_id")

            # Skip the current meeting
            if meeting_id == exclude_meeting_id:
                continue

            try:
                # Get extraction for this meeting
                extraction = extractions_container.read_item(
                    item=f"extraction_{meeting_id}",
                    partition_key=meeting_id
                )

                # Extract participants from semantic input
                extraction_results = extraction.get("extraction_results", {})

                # Try to get participants from summary
                summary = extraction_results.get("summary", {})
                metadata = extraction_results.get("meta_data", {})

                # Get participant emails - try multiple sources
                meeting_participants = []

                # From metadata
                if metadata:
                    sentiment = metadata.get("sentiment_analysis", {})
                    participant_sentiments = sentiment.get("participant_sentiments", [])
                    for p in participant_sentiments:
                        participant_name = p.get("participant", "")
                        if participant_name:
                            meeting_participants.append(participant_name.lower())

                # Calculate overlap
                meeting_participant_set = set(meeting_participants)
                overlap = participant_set & meeting_participant_set

                # Require at least 2 matching participants or 50% overlap
                min_overlap = max(2, len(participant_set) // 2)

                if len(overlap) >= min_overlap:
                    # Fetch executive summary
                    executive_summary = summary.get("executive_summary", "No summary available")
                    action_items = extraction_results.get("actions", {}).get("action_items", [])

                    similar_meetings.append({
                        "meeting_id": meeting_id,
                        "date": meeting.get("scheduled_start", ""),
                        "title": meeting.get("meeting_title", "Untitled Meeting"),
                        "executive_summary": executive_summary[:200] + "..." if len(executive_summary) > 200 else executive_summary,
                        "open_action_items_count": len([a for a in action_items]),
                        "participant_overlap": len(overlap)
                    })

            except Exception as e:
                logger.debug(f"[MEETING-PREP] Could not process meeting {meeting_id}: {e}")
                continue

            if len(similar_meetings) >= limit:
                break

        # Sort by date descending (most recent first)
        similar_meetings.sort(key=lambda x: x.get("date", ""), reverse=True)

        return similar_meetings[:limit]

    async def _aggregate_open_action_items(
        self,
        previous_meetings: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Aggregate unresolved action items from previous meetings

        Args:
            previous_meetings: List of previous meeting summaries

        Returns:
            List of open action items with metadata
        """
        extractions_container = get_cosmos_container("recall-extractions")

        open_items = []

        for meeting in previous_meetings:
            meeting_id = meeting.get("meeting_id")

            try:
                extraction = extractions_container.read_item(
                    item=f"extraction_{meeting_id}",
                    partition_key=meeting_id
                )

                action_items = extraction.get("extraction_results", {}).get("actions", {}).get("action_items", [])

                for item in action_items:
                    # Determine status based on due date
                    due_date_str = item.get("due_date")
                    status = "open"

                    if due_date_str:
                        try:
                            # Parse due date
                            due_date = datetime.fromisoformat(due_date_str.replace("Z", "+00:00"))
                            if due_date < datetime.now(timezone.utc):
                                status = "overdue"
                        except:
                            pass

                    open_items.append({
                        "task": item.get("task", ""),
                        "assignee": item.get("assignee", "Unassigned"),
                        "due_date": due_date_str,
                        "priority": item.get("priority", "medium"),
                        "from_meeting_id": meeting_id,
                        "from_meeting_date": meeting.get("date", ""),
                        "from_meeting_title": meeting.get("title", ""),
                        "status": status
                    })

            except Exception as e:
                logger.debug(f"[MEETING-PREP] Could not extract action items from meeting {meeting_id}: {e}")
                continue

        # Sort by priority (high first) then by due date
        def sort_key(item):
            priority_order = {"high": 0, "medium": 1, "low": 2}
            priority = priority_order.get(item.get("priority", "medium"), 1)
            due_date = item.get("due_date") or "9999-12-31"
            return (priority, due_date)

        open_items.sort(key=sort_key)

        # Limit to top 10 most important items
        return open_items[:10]

    async def _extract_pending_decisions(
        self,
        previous_meetings: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Extract decisions that need follow-up

        Args:
            previous_meetings: List of previous meeting summaries

        Returns:
            List of pending decisions
        """
        extractions_container = get_cosmos_container("recall-extractions")

        pending = []

        for meeting in previous_meetings:
            meeting_id = meeting.get("meeting_id")

            try:
                extraction = extractions_container.read_item(
                    item=f"extraction_{meeting_id}",
                    partition_key=meeting_id
                )

                decisions = extraction.get("extraction_results", {}).get("decisions", {}).get("decisions_made", [])

                # Extract decisions that mention follow-up keywords
                follow_up_keywords = [
                    "follow-up", "follow up", "revisit", "pending", "tbd",
                    "to be determined", "discuss later", "table", "defer"
                ]

                for decision in decisions:
                    rationale = decision.get("rationale", "").lower()
                    decision_text = decision.get("decision", "").lower()

                    # Check if this decision needs follow-up
                    if any(keyword in rationale or keyword in decision_text for keyword in follow_up_keywords):
                        pending.append({
                            "decision": decision.get("decision", ""),
                            "rationale": decision.get("rationale", ""),
                            "decision_maker": decision.get("decision_maker", "Unknown"),
                            "from_meeting_id": meeting_id,
                            "from_meeting_date": meeting.get("date", ""),
                            "from_meeting_title": meeting.get("title", "")
                        })

            except Exception as e:
                logger.debug(f"[MEETING-PREP] Could not extract decisions from meeting {meeting_id}: {e}")
                continue

        # Limit to top 5 pending decisions
        return pending[:5]

    async def _generate_suggested_agenda(
        self,
        previous_meetings: List[Dict[str, Any]],
        open_action_items: List[Dict[str, Any]],
        pending_decisions: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Use AI to generate suggested agenda based on context

        Args:
            previous_meetings: List of previous meeting summaries
            open_action_items: Open action items requiring follow-up
            pending_decisions: Pending decisions

        Returns:
            List of suggested agenda items
        """
        try:
            from openai import AsyncOpenAI

            # Get OpenAI API key
            api_key = os.environ.get("OPENAI_API_KEY")
            if not api_key:
                from shared.utils import get_openai_api_key
                get_openai_api_key()
                api_key = os.environ.get("OPENAI_API_KEY")

            if not api_key:
                logger.warning("[MEETING-PREP] No OpenAI API key available for agenda generation")
                return self._generate_fallback_agenda(open_action_items, pending_decisions)

            client = AsyncOpenAI(api_key=api_key)

            # Build context for AI (limit size to avoid token issues)
            context_parts = []

            if previous_meetings:
                recent_meetings = previous_meetings[:3]
                context_parts.append("Previous meetings:")
                for m in recent_meetings:
                    context_parts.append(f"- {m.get('title', 'Untitled')} ({m.get('date', '')}): {m.get('executive_summary', '')[:100]}")

            if open_action_items:
                top_items = open_action_items[:5]
                context_parts.append("\nOpen action items:")
                for item in top_items:
                    context_parts.append(f"- {item.get('task', '')} (Assigned to: {item.get('assignee', 'Unassigned')})")

            if pending_decisions:
                context_parts.append("\nPending decisions:")
                for decision in pending_decisions:
                    context_parts.append(f"- {decision.get('decision', '')}")

            context = "\n".join(context_parts)

            if not context.strip():
                return ["Review meeting objectives", "Discuss progress", "Next steps"]

            prompt = f"""Based on this context, suggest a logical agenda for the upcoming meeting.

{context}

Generate 3-5 concise, actionable agenda items that address:
1. Status updates on open action items
2. Resolution of pending decisions
3. Follow-up on unresolved topics

Return ONLY a JSON object with this exact format:
{{"agenda_items": ["Item 1", "Item 2", "Item 3"]}}

Keep each item under 10 words."""

            response = await client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a meeting agenda expert. Generate concise, actionable agenda items."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                response_format={"type": "json_object"}
            )

            result = json.loads(response.choices[0].message.content)
            agenda_items = result.get("agenda_items", [])

            logger.info(f"[MEETING-PREP] AI generated {len(agenda_items)} agenda items")

            return agenda_items if agenda_items else self._generate_fallback_agenda(open_action_items, pending_decisions)

        except Exception as e:
            logger.error(f"[MEETING-PREP] Failed to generate AI agenda: {e}", exc_info=True)
            return self._generate_fallback_agenda(open_action_items, pending_decisions)

    def _generate_fallback_agenda(
        self,
        open_action_items: List[Dict[str, Any]],
        pending_decisions: List[Dict[str, Any]]
    ) -> List[str]:
        """Generate basic agenda when AI is unavailable"""
        agenda = []

        if open_action_items:
            agenda.append("Review open action items")

        if pending_decisions:
            agenda.append("Discuss pending decisions")

        agenda.extend([
            "Progress updates",
            "Next steps and priorities"
        ])

        return agenda

    async def _analyze_smart_scheduling(
        self,
        participants: List[str],
        scheduled_start: datetime
    ) -> Dict[str, Any]:
        """
        Analyze meeting timing and provide scheduling recommendations

        Args:
            participants: List of participant emails
            scheduled_start: Proposed meeting start time

        Returns:
            Dict with scheduling analysis and suggestions
        """
        try:
            # Basic analysis
            hour = scheduled_start.hour
            day_of_week = scheduled_start.strftime("%A")

            # Time zone considerations
            recommendations = []
            warnings = []

            # Check if meeting is outside typical working hours (9 AM - 5 PM)
            if hour < 9:
                warnings.append(f"Early meeting at {hour}:00 - some participants may not be available")
            elif hour >= 17:
                warnings.append(f"Late meeting at {hour}:00 - consider time zones and work-life balance")

            # Check day of week
            if day_of_week in ["Monday", "Friday"]:
                recommendations.append(f"{day_of_week} meetings - consider mid-week for better attendance")

            # Meeting fatigue check (if it's late in the day)
            if hour >= 15:
                recommendations.append("Afternoon slot - keep meeting focused and energetic")

            # Optimal times
            if 10 <= hour <= 14:
                recommendations.append("✓ Optimal meeting time (mid-morning to early afternoon)")

            return {
                "scheduled_time": scheduled_start.isoformat(),
                "day_of_week": day_of_week,
                "hour": hour,
                "warnings": warnings,
                "recommendations": recommendations,
                "optimal_time": 10 <= hour <= 14
            }

        except Exception as e:
            logger.error(f"[MEETING-PREP] Failed to analyze scheduling: {e}")
            return {
                "scheduled_time": scheduled_start.isoformat(),
                "warnings": [],
                "recommendations": [],
                "optimal_time": True
            }
