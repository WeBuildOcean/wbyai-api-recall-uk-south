"""
Meeting Preparation Service
Generates comprehensive briefing packs for upcoming meetings
"""

import logging
import json
import os
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timezone, timedelta
from shared.utils import get_cosmos_container
from shared.models import BriefingPackContent

logger = logging.getLogger(__name__)


def _match_status_to_item(
    item: Dict[str, Any],
    statuses: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """Match a stored completion status to an action item by task + assignee."""
    task = item.get("task", "").strip().lower()
    assignee = item.get("assignee", "").strip().lower()

    for status in statuses:
        stored_task = status.get("action_item_task", "").strip().lower()
        stored_assignee = status.get("action_item_assignee", "").strip().lower()
        if stored_task == task and stored_assignee == assignee:
            return status

    return None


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
            limit=5,
            user_id=user_id
        )
        logger.info(f"[MEETING-PREP] Found {len(previous_meetings)} similar previous meetings")

        # 2. Aggregate action items and cross-reference with email intelligence
        open_action_items, completed_action_items, email_intel_summary = (
            await self._aggregate_action_items_with_intelligence(
                previous_meetings, user_id
            )
        )
        logger.info(
            f"[MEETING-PREP] Action items: {len(open_action_items)} open, "
            f"{len(completed_action_items)} completed"
        )

        # 3. Extract pending decisions
        pending_decisions = await self._extract_pending_decisions(
            previous_meetings
        )
        logger.info(f"[MEETING-PREP] Found {len(pending_decisions)} pending decisions")

        # 4. Generate AI-powered agenda suggestions (skip completed items)
        suggested_agenda = await self._generate_suggested_agenda(
            previous_meetings,
            open_action_items,
            pending_decisions,
            completed_action_items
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
            completed_action_items=completed_action_items,
            pending_decisions=pending_decisions,
            suggested_agenda=suggested_agenda,
            smart_scheduling_suggestions=smart_scheduling,
            email_intelligence_summary=email_intel_summary
        )

        logger.info(f"[MEETING-PREP] Briefing pack generated successfully for meeting {meeting_id}")

        return briefing_content

    async def _find_similar_meetings(
        self,
        participants: List[str],
        exclude_meeting_id: str,
        limit: int = 5,
        user_id: str = None
    ) -> List[Dict[str, Any]]:
        """
        Find previous meetings with similar participant group or same user

        Args:
            participants: List of participant emails/IDs
            exclude_meeting_id: Meeting to exclude from results
            limit: Maximum number of meetings to return
            user_id: Optional user ID to match meetings by organizer

        Returns:
            List of similar meeting summaries
        """
        meetings_container = get_cosmos_container("recall-meetings")
        extractions_container = get_cosmos_container("recall-extractions")

        # If we have a user_id, prioritize meetings by the same user
        if user_id:
            query = f"""
            SELECT c.meeting_id, c.scheduled_start, c.meeting_title, c.bot_id, c.user_id
            FROM c
            WHERE c.status = 'completed'
            AND c.user_id = '{user_id}'
            ORDER BY c.scheduled_start DESC
            OFFSET 0 LIMIT 50
            """
        else:
            query = """
            SELECT c.meeting_id, c.scheduled_start, c.meeting_title, c.bot_id, c.user_id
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

        # Filter by participant overlap or same user
        similar_meetings = []
        participant_set = set(p.lower() for p in participants if p)

        for meeting in all_meetings:
            meeting_id = meeting.get("meeting_id")

            # Skip the current meeting
            if meeting_id == exclude_meeting_id:
                continue

            try:
                # If matching by user_id, all completed meetings for this user are relevant
                if user_id and meeting.get("user_id") == user_id:
                    # Get extraction for this meeting
                    try:
                        extraction = extractions_container.read_item(
                            item=f"extraction_{meeting_id}",
                            partition_key=meeting_id
                        )
                        extraction_results = extraction.get("extraction_results", {})
                        summary = extraction_results.get("summary", {})
                    except:
                        # Meeting doesn't have extraction yet, skip
                        continue
                    # Fetch executive summary
                    executive_summary = summary.get("executive_summary", "No summary available")
                    action_items = extraction_results.get("actions", {}).get("action_items", [])

                    similar_meetings.append({
                        "meeting_id": meeting_id,
                        "date": meeting.get("scheduled_start", ""),
                        "title": meeting.get("meeting_title", "Untitled Meeting"),
                        "executive_summary": executive_summary[:200] + "..." if len(executive_summary) > 200 else executive_summary,
                        "open_action_items_count": len([a for a in action_items]),
                        "participant_overlap": 0  # Matched by user_id
                    })

            except Exception as e:
                logger.debug(f"[MEETING-PREP] Could not process meeting {meeting_id}: {e}")
                continue

            if len(similar_meetings) >= limit:
                break

        # Sort by date descending (most recent first)
        similar_meetings.sort(key=lambda x: x.get("date", ""), reverse=True)

        return similar_meetings[:limit]

    async def _aggregate_action_items_with_intelligence(
        self,
        previous_meetings: List[Dict[str, Any]],
        user_id: str
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """
        Aggregate action items from previous meetings and cross-reference
        with email intelligence completion statuses.

        Args:
            previous_meetings: List of previous meeting summaries
            user_id: User's email address for checking intelligence settings

        Returns:
            Tuple of (open_items, completed_items, intelligence_summary)
        """
        extractions_container = get_cosmos_container("recall-extractions")

        all_items = []

        for meeting in previous_meetings:
            meeting_id = meeting.get("meeting_id")

            try:
                extraction = extractions_container.read_item(
                    item=f"extraction_{meeting_id}",
                    partition_key=meeting_id
                )

                action_items = (
                    extraction
                    .get("extraction_results", {})
                    .get("actions", {})
                    .get("action_items", [])
                )

                for item in action_items:
                    due_date_str = item.get("due_date")
                    status = "open"

                    if due_date_str:
                        try:
                            due_date = datetime.fromisoformat(
                                due_date_str.replace("Z", "+00:00")
                            )
                            if due_date < datetime.now(timezone.utc):
                                status = "overdue"
                        except Exception:
                            pass

                    all_items.append({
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
                logger.debug(
                    f"[MEETING-PREP] Could not extract action items "
                    f"from meeting {meeting_id}: {e}"
                )
                continue

        # Cross-reference with email intelligence statuses
        open_items = []
        completed_items = []
        intel_summary = None

        # Collect statuses from all referenced meetings
        meeting_ids = {item.get("from_meeting_id") for item in all_items}
        all_statuses = []

        try:
            status_container = get_cosmos_container("recall-action-item-status")
            for mid in meeting_ids:
                if not mid:
                    continue
                try:
                    statuses = list(status_container.query_items(
                        query="SELECT * FROM c WHERE c.meeting_id = @mid",
                        parameters=[{"name": "@mid", "value": mid}],
                        enable_cross_partition_query=True
                    ))
                    all_statuses.extend(statuses)
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"[MEETING-PREP] Could not read action item statuses: {e}")

        # Classify items based on intelligence data
        for item in all_items:
            matched_status = _match_status_to_item(item, all_statuses)

            if matched_status and matched_status.get("status") == "completed":
                completed_items.append({
                    **item,
                    "status": "completed",
                    "confidence": matched_status.get("confidence", 0),
                    "evidence_summary": matched_status.get("evidence_summary", ""),
                    "evidence_email_subject": matched_status.get("evidence_email_subject"),
                    "evidence_date": matched_status.get("evidence_date"),
                })
            elif matched_status and matched_status.get("status") == "in_progress":
                open_items.append({
                    **item,
                    "status": "in_progress",
                    "evidence_summary": matched_status.get("evidence_summary", ""),
                })
            else:
                open_items.append(item)

        # Build intelligence summary if we had any statuses
        if all_statuses:
            last_scan = max(
                (s.get("last_scanned_at", "") for s in all_statuses),
                default=None
            )
            intel_summary = {
                "items_scanned": len(all_statuses),
                "completed_detected": len(completed_items),
                "last_scanned_at": last_scan,
                "source": "email_intelligence"
            }

        # Sort open items by priority then due date
        def sort_key(item):
            priority_order = {"high": 0, "medium": 1, "low": 2}
            priority = priority_order.get(item.get("priority", "medium"), 1)
            due_date = item.get("due_date") or "9999-12-31"
            return (priority, due_date)

        open_items.sort(key=sort_key)

        return open_items[:10], completed_items[:10], intel_summary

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
        pending_decisions: List[Dict[str, Any]],
        completed_action_items: Optional[List[Dict[str, Any]]] = None
    ) -> List[str]:
        """
        Use AI to generate suggested agenda based on context

        Args:
            previous_meetings: List of previous meeting summaries
            open_action_items: Open action items requiring follow-up
            pending_decisions: Pending decisions
            completed_action_items: Items completed since last meeting (skip these)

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

            if completed_action_items:
                context_parts.append("\nCompleted since last meeting (do NOT include in agenda):")
                for item in completed_action_items[:5]:
                    context_parts.append(f"- {item.get('task', '')} (Done: {item.get('evidence_summary', '')})")

            if open_action_items:
                top_items = open_action_items[:5]
                context_parts.append("\nStill outstanding action items (focus agenda on these):")
                for item in top_items:
                    status_label = "OVERDUE" if item.get("status") == "overdue" else "open"
                    context_parts.append(f"- [{status_label}] {item.get('task', '')} (Assigned to: {item.get('assignee', 'Unassigned')})")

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
1. Status updates on OPEN action items only (skip completed ones)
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
        Advanced scheduling analysis with timezone, workload, and fatigue detection

        Args:
            participants: List of participant emails
            scheduled_start: Proposed meeting start time

        Returns:
            Dict with comprehensive scheduling analysis and suggestions
        """
        try:
            # Basic time analysis
            hour = scheduled_start.hour
            day_of_week = scheduled_start.strftime("%A")

            recommendations = []
            warnings = []

            # 1. Time zone analysis for participants
            timezone_analysis = await self._analyze_participant_timezones(
                participants, scheduled_start
            )
            if timezone_analysis.get("warnings"):
                warnings.extend(timezone_analysis["warnings"])
            if timezone_analysis.get("recommendations"):
                recommendations.extend(timezone_analysis["recommendations"])

            # 2. Workload balancing - check meeting density on this day
            workload_analysis = await self._analyze_meeting_workload(
                participants, scheduled_start
            )
            if workload_analysis.get("high_density"):
                warnings.append(f"High meeting density on {day_of_week} - {workload_analysis['meeting_count']} meetings scheduled")
            if workload_analysis.get("recommendations"):
                recommendations.extend(workload_analysis["recommendations"])

            # 3. Meeting fatigue detection
            fatigue_analysis = await self._detect_meeting_fatigue(
                participants, scheduled_start
            )
            if fatigue_analysis.get("fatigue_risk"):
                warnings.append(fatigue_analysis["warning"])
            if fatigue_analysis.get("recommendations"):
                recommendations.extend(fatigue_analysis["recommendations"])

            # 4. Conflict detection with other meetings
            conflict_analysis = await self._detect_scheduling_conflicts(
                participants, scheduled_start
            )
            if conflict_analysis.get("conflicts"):
                warnings.extend(conflict_analysis["warnings"])

            # 5. Check if meeting is outside typical working hours (9 AM - 5 PM)
            if hour < 9:
                warnings.append(f"⏰ Early meeting at {hour}:00 - some participants may not be available")
            elif hour >= 17:
                warnings.append(f"⏰ Late meeting at {hour}:00 - consider time zones and work-life balance")

            # 6. Day of week recommendations
            if day_of_week in ["Monday", "Friday"]:
                recommendations.append(f"📅 {day_of_week} meeting - consider mid-week (Tue-Thu) for better focus")
            elif day_of_week in ["Saturday", "Sunday"]:
                warnings.append(f"⚠️ Weekend meeting - ensure all participants are available")

            # 7. Optimal time windows
            if 10 <= hour <= 11:
                recommendations.append("✓ Optimal time: Late morning (high energy, pre-lunch)")
            elif 14 <= hour <= 15:
                recommendations.append("✓ Good time: Early afternoon (post-lunch recovery)")
            elif 9 <= hour < 10:
                recommendations.append("⚡ Morning meeting: Participants may need warm-up time")
            elif 15 < hour <= 16:
                recommendations.append("💤 Late afternoon: Keep meeting energetic and focused")

            # 8. Historical pattern analysis
            historical_patterns = await self._analyze_historical_meeting_patterns(
                participants, scheduled_start
            )
            if historical_patterns.get("typical_meeting_time"):
                typical_time = historical_patterns["typical_meeting_time"]
                if abs(hour - typical_time) > 2:
                    recommendations.append(f"💡 This group typically meets around {typical_time}:00")

            return {
                "scheduled_time": scheduled_start.isoformat(),
                "day_of_week": day_of_week,
                "hour": hour,
                "warnings": warnings,
                "recommendations": recommendations,
                "optimal_time": 10 <= hour <= 14 and day_of_week not in ["Saturday", "Sunday"],
                "timezone_considerations": timezone_analysis,
                "workload_analysis": workload_analysis,
                "fatigue_risk": fatigue_analysis.get("fatigue_risk", False),
                "conflicts_detected": len(conflict_analysis.get("conflicts", [])),
                "historical_patterns": historical_patterns
            }

        except Exception as e:
            logger.error(f"[MEETING-PREP] Failed to analyze scheduling: {e}")
            return {
                "scheduled_time": scheduled_start.isoformat(),
                "warnings": ["Could not perform advanced scheduling analysis"],
                "recommendations": [],
                "optimal_time": True
            }

    async def _analyze_participant_timezones(
        self,
        participants: List[str],
        scheduled_start: datetime
    ) -> Dict[str, Any]:
        """Analyze timezone distribution of participants"""
        warnings = []
        recommendations = []

        # Note: In production, you would fetch actual timezone data from user profiles
        # For now, we infer from domain or provide general recommendations

        try:
            hour = scheduled_start.hour

            # General timezone recommendations
            if 8 <= hour <= 10:
                recommendations.append("🌍 Good for East Coast/Europe collaboration")
            elif 14 <= hour <= 16:
                recommendations.append("🌍 Good for West Coast/Asia-Pacific collaboration")

            return {
                "warnings": warnings,
                "recommendations": recommendations,
                "timezone_friendly": True
            }
        except Exception as e:
            logger.debug(f"[MEETING-PREP] Timezone analysis error: {e}")
            return {"warnings": [], "recommendations": [], "timezone_friendly": True}

    async def _analyze_meeting_workload(
        self,
        participants: List[str],
        scheduled_start: datetime
    ) -> Dict[str, Any]:
        """Analyze meeting density to prevent overload"""
        try:
            meetings_container = get_cosmos_container("recall-meetings")

            # Query meetings on the same day
            day_start = scheduled_start.replace(hour=0, minute=0, second=0, microsecond=0)
            day_end = scheduled_start.replace(hour=23, minute=59, second=59)

            # Count meetings for participants on this day
            query = f"""
            SELECT VALUE COUNT(1)
            FROM c
            WHERE c.status IN ('scheduled', 'in_progress')
            AND c.scheduled_start >= '{day_start.isoformat()}'
            AND c.scheduled_start <= '{day_end.isoformat()}'
            """

            result = list(meetings_container.query_items(
                query,
                enable_cross_partition_query=True
            ))

            meeting_count = result[0] if result else 0

            recommendations = []
            high_density = meeting_count >= 4

            if high_density:
                recommendations.append("📊 Consider consolidating meetings to reduce context switching")
            elif meeting_count >= 6:
                recommendations.append("🔴 Very high meeting density - consider rescheduling some meetings")

            return {
                "meeting_count": meeting_count,
                "high_density": high_density,
                "recommendations": recommendations
            }

        except Exception as e:
            logger.debug(f"[MEETING-PREP] Workload analysis error: {e}")
            return {"meeting_count": 0, "high_density": False, "recommendations": []}

    async def _detect_meeting_fatigue(
        self,
        participants: List[str],
        scheduled_start: datetime
    ) -> Dict[str, Any]:
        """Detect potential meeting fatigue patterns"""
        try:
            meetings_container = get_cosmos_container("recall-meetings")

            # Check for back-to-back meetings
            window_before = scheduled_start - timedelta(hours=1)
            window_after = scheduled_start + timedelta(hours=2)

            query = f"""
            SELECT c.scheduled_start, c.meeting_title
            FROM c
            WHERE c.status IN ('scheduled', 'in_progress')
            AND c.scheduled_start >= '{window_before.isoformat()}'
            AND c.scheduled_start <= '{window_after.isoformat()}'
            ORDER BY c.scheduled_start
            """

            nearby_meetings = list(meetings_container.query_items(
                query,
                enable_cross_partition_query=True,
                max_item_count=5
            ))

            fatigue_risk = len(nearby_meetings) >= 3
            warning = None
            recommendations = []

            if fatigue_risk:
                warning = "⚠️ Back-to-back meetings detected - participants may experience fatigue"
                recommendations.append("💡 Consider adding 15-minute buffer between meetings")
                recommendations.append("☕ Suggest shorter meeting duration or breaks")

            return {
                "fatigue_risk": fatigue_risk,
                "nearby_meetings_count": len(nearby_meetings),
                "warning": warning,
                "recommendations": recommendations
            }

        except Exception as e:
            logger.debug(f"[MEETING-PREP] Fatigue detection error: {e}")
            return {"fatigue_risk": False, "recommendations": []}

    async def _detect_scheduling_conflicts(
        self,
        participants: List[str],
        scheduled_start: datetime
    ) -> Dict[str, Any]:
        """Detect potential scheduling conflicts"""
        try:
            meetings_container = get_cosmos_container("recall-meetings")

            # Check for overlapping meetings (within 30 minutes)
            conflict_window_start = scheduled_start - timedelta(minutes=30)
            conflict_window_end = scheduled_start + timedelta(minutes=30)

            query = f"""
            SELECT c.meeting_id, c.meeting_title, c.scheduled_start
            FROM c
            WHERE c.status = 'scheduled'
            AND c.scheduled_start >= '{conflict_window_start.isoformat()}'
            AND c.scheduled_start <= '{conflict_window_end.isoformat()}'
            """

            conflicting_meetings = list(meetings_container.query_items(
                query,
                enable_cross_partition_query=True,
                max_item_count=5
            ))

            warnings = []
            if conflicting_meetings:
                warnings.append(f"⚠️ {len(conflicting_meetings)} potential scheduling conflict(s) detected")

            return {
                "conflicts": conflicting_meetings,
                "warnings": warnings
            }

        except Exception as e:
            logger.debug(f"[MEETING-PREP] Conflict detection error: {e}")
            return {"conflicts": [], "warnings": []}

    async def _analyze_historical_meeting_patterns(
        self,
        participants: List[str],
        scheduled_start: datetime
    ) -> Dict[str, Any]:
        """Analyze historical meeting patterns for this participant group"""
        try:
            meetings_container = get_cosmos_container("recall-meetings")

            # Find previous meetings with similar participants (last 90 days)
            past_90_days = scheduled_start - timedelta(days=90)

            query = f"""
            SELECT c.scheduled_start
            FROM c
            WHERE c.status = 'completed'
            AND c.scheduled_start >= '{past_90_days.isoformat()}'
            ORDER BY c.scheduled_start DESC
            """

            historical_meetings = list(meetings_container.query_items(
                query,
                enable_cross_partition_query=True,
                max_item_count=20
            ))

            if not historical_meetings:
                return {"typical_meeting_time": None, "average_duration": None}

            # Calculate typical meeting time
            meeting_hours = []
            for meeting in historical_meetings:
                try:
                    start_time = datetime.fromisoformat(meeting["scheduled_start"].replace('Z', '+00:00'))
                    meeting_hours.append(start_time.hour)
                except:
                    continue

            typical_time = sum(meeting_hours) // len(meeting_hours) if meeting_hours else None

            return {
                "typical_meeting_time": typical_time,
                "historical_meetings_count": len(historical_meetings),
                "meeting_hours": meeting_hours
            }

        except Exception as e:
            logger.debug(f"[MEETING-PREP] Historical pattern analysis error: {e}")
            return {"typical_meeting_time": None}
