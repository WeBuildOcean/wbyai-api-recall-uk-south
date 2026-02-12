"""
Azure Communication Services Email Service
Handles all email sending for meeting preparation and post-meeting summaries
"""

import logging
import os
from typing import Dict, Any, Optional
from datetime import datetime
from azure.communication.email import EmailClient, EmailContent, EmailAddress, EmailMessage, EmailRecipients

logger = logging.getLogger(__name__)


class EmailService:
    """Service for sending emails via Azure Communication Services"""

    def __init__(self):
        """Initialize Azure Communication Services Email client"""
        # Will be initialized when Key Vault access is available
        self._email_client: Optional[EmailClient] = None
        self._sender_email: Optional[str] = None
        self._initialized = False

    def _ensure_initialized(self):
        """Lazy initialization of email client when credentials are available"""
        if self._initialized:
            return

        try:
            from shared.utils import get_secret

            # Get ACS connection string and sender email from Key Vault
            connection_string = get_secret("ACS-CONN")

            # Try to get sender email, fallback to default if not set
            try:
                self._sender_email = get_secret("ACS-EMAIL-SENDER")
            except:
                # Fallback to default Azure subdomain format
                self._sender_email = "DoNotReply@outreach-uksouth.azurecomm.net"
                logger.warning(f"[EMAIL] ACS-EMAIL-SENDER not found, using default: {self._sender_email}")

            # Initialize email client
            self._email_client = EmailClient.from_connection_string(connection_string)
            self._initialized = True

            logger.info(f"[EMAIL] Azure Communication Services initialized with sender: {self._sender_email}")

        except Exception as e:
            logger.error(f"[EMAIL] Failed to initialize Azure Communication Services: {e}")
            raise

    async def send_briefing_pack(
        self,
        recipient_email: str,
        recipient_name: str,
        meeting_title: str,
        briefing_content: Dict[str, Any],
        meeting_id: str
    ) -> bool:
        """
        Send 24-hour advance briefing pack email

        Args:
            recipient_email: Recipient's email address
            recipient_name: Recipient's display name
            meeting_title: Title of the upcoming meeting
            briefing_content: Briefing pack data (previous meetings, action items, agenda)
            meeting_id: Meeting identifier for tracking

        Returns:
            True if email sent successfully, False otherwise
        """
        self._ensure_initialized()

        try:
            # Build email content
            subject = f"📋 Briefing Pack: {meeting_title}"
            html_body = self._render_briefing_pack_html(
                recipient_name=recipient_name,
                meeting_title=meeting_title,
                briefing_content=briefing_content
            )
            plain_text_body = self._render_briefing_pack_text(
                recipient_name=recipient_name,
                meeting_title=meeting_title,
                briefing_content=briefing_content
            )

            # Send email
            success = await self._send_email(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                html_body=html_body,
                plain_text_body=plain_text_body,
                email_type="briefing_pack",
                meeting_id=meeting_id
            )

            if success:
                logger.info(f"[EMAIL] Briefing pack sent to {recipient_email} for meeting {meeting_id}")
            else:
                logger.error(f"[EMAIL] Failed to send briefing pack to {recipient_email}")

            return success

        except Exception as e:
            logger.error(f"[EMAIL] Error sending briefing pack to {recipient_email}: {e}", exc_info=True)
            return False

    async def send_post_meeting_summary(
        self,
        recipient_email: str,
        recipient_name: str,
        meeting_title: str,
        summary_content: Dict[str, Any],
        meeting_id: str
    ) -> bool:
        """
        Send post-meeting summary email with action items and decisions

        Args:
            recipient_email: Recipient's email address
            recipient_name: Recipient's display name
            meeting_title: Title of the completed meeting
            summary_content: Email summary from email_summary_writer agent
            meeting_id: Meeting identifier for tracking

        Returns:
            True if email sent successfully, False otherwise
        """
        self._ensure_initialized()

        try:
            # Build email content
            subject = summary_content.get("subject", f"Meeting Summary: {meeting_title}")
            html_body = self._render_post_meeting_html(
                recipient_name=recipient_name,
                meeting_title=meeting_title,
                summary_content=summary_content
            )
            plain_text_body = self._render_post_meeting_text(
                recipient_name=recipient_name,
                meeting_title=meeting_title,
                summary_content=summary_content
            )

            # Send email
            success = await self._send_email(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                html_body=html_body,
                plain_text_body=plain_text_body,
                email_type="post_meeting_summary",
                meeting_id=meeting_id
            )

            if success:
                logger.info(f"[EMAIL] Post-meeting summary sent to {recipient_email} for meeting {meeting_id}")
            else:
                logger.error(f"[EMAIL] Failed to send post-meeting summary to {recipient_email}")

            return success

        except Exception as e:
            logger.error(f"[EMAIL] Error sending post-meeting summary to {recipient_email}: {e}", exc_info=True)
            return False

    async def send_questionnaire(
        self,
        recipient_email: str,
        recipient_name: str,
        meeting_title: str,
        meeting_id: str,
        questionnaire_url: str,
        scheduled_start: str
    ) -> bool:
        """
        Send pre-meeting questionnaire invitation email

        Args:
            recipient_email: Recipient's email address
            recipient_name: Recipient's display name
            meeting_title: Title of the upcoming meeting
            meeting_id: Meeting identifier for tracking
            questionnaire_url: URL to the questionnaire form
            scheduled_start: Meeting scheduled start time (ISO format)

        Returns:
            True if email sent successfully, False otherwise
        """
        self._ensure_initialized()

        try:
            # Build email content
            subject = f"📝 Pre-Meeting Questionnaire: {meeting_title}"
            html_body = self._render_questionnaire_html(
                recipient_name=recipient_name,
                meeting_title=meeting_title,
                questionnaire_url=questionnaire_url,
                scheduled_start=scheduled_start
            )
            plain_text_body = self._render_questionnaire_text(
                recipient_name=recipient_name,
                meeting_title=meeting_title,
                questionnaire_url=questionnaire_url,
                scheduled_start=scheduled_start
            )

            # Send email
            success = await self._send_email(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                html_body=html_body,
                plain_text_body=plain_text_body,
                email_type="questionnaire",
                meeting_id=meeting_id
            )

            if success:
                logger.info(f"[EMAIL] Questionnaire sent to {recipient_email} for meeting {meeting_id}")
            else:
                logger.error(f"[EMAIL] Failed to send questionnaire to {recipient_email}")

            return success

        except Exception as e:
            logger.error(f"[EMAIL] Error sending questionnaire to {recipient_email}: {e}", exc_info=True)
            return False

    async def _send_email(
        self,
        recipient_email: str,
        recipient_name: str,
        subject: str,
        html_body: str,
        plain_text_body: str,
        email_type: str,
        meeting_id: str
    ) -> bool:
        """
        Internal method to send email via Azure Communication Services

        Args:
            recipient_email: Recipient's email address
            recipient_name: Recipient's display name
            subject: Email subject line
            html_body: HTML email body
            plain_text_body: Plain text fallback
            email_type: Type of email (briefing_pack, post_meeting_summary)
            meeting_id: Meeting identifier for tracking

        Returns:
            True if email sent successfully, False otherwise
        """
        try:
            # Create email message
            message = EmailMessage(
                sender=self._sender_email,
                content=EmailContent(
                    subject=subject,
                    plain_text=plain_text_body,
                    html=html_body
                ),
                recipients=EmailRecipients(
                    to=[EmailAddress(email=recipient_email, display_name=recipient_name)]
                )
            )

            # Send email
            poller = self._email_client.begin_send(message)
            result = poller.result()

            # Track delivery
            await self._track_email_delivery(
                meeting_id=meeting_id,
                recipient_email=recipient_email,
                email_type=email_type,
                delivery_status="sent",
                message_id=result.message_id if hasattr(result, 'message_id') else None
            )

            return True

        except Exception as e:
            logger.error(f"[EMAIL] Azure Communication Services send failed: {e}", exc_info=True)

            # Track failure
            await self._track_email_delivery(
                meeting_id=meeting_id,
                recipient_email=recipient_email,
                email_type=email_type,
                delivery_status="failed",
                error_message=str(e)
            )

            return False

    async def _track_email_delivery(
        self,
        meeting_id: str,
        recipient_email: str,
        email_type: str,
        delivery_status: str,
        message_id: Optional[str] = None,
        error_message: Optional[str] = None
    ):
        """Track email delivery in Cosmos DB for monitoring"""
        try:
            from shared.utils import get_cosmos_container
            from shared.models import EmailDeliveryRecord

            delivery_container = get_cosmos_container("recall-email-delivery")

            record = EmailDeliveryRecord(
                id=f"{email_type}_{meeting_id}_{recipient_email}_{datetime.utcnow().isoformat()}",
                meeting_id=meeting_id,
                recipient_email=recipient_email,
                email_type=email_type,
                sent_at=datetime.utcnow() if delivery_status == "sent" else None,
                delivery_status=delivery_status,
                error_message=error_message
            )

            delivery_container.upsert_item(record.dict())
            logger.info(f"[EMAIL] Delivery tracked: {delivery_status} to {recipient_email}")

        except Exception as e:
            logger.warning(f"[EMAIL] Failed to track delivery: {e}")
            # Don't fail email sending if tracking fails

    def _render_briefing_pack_html(
        self,
        recipient_name: str,
        meeting_title: str,
        briefing_content: Dict[str, Any]
    ) -> str:
        """Render briefing pack HTML email template"""
        from html import escape

        previous_meetings = briefing_content.get("previous_meetings", [])
        open_action_items = briefing_content.get("open_action_items", [])
        completed_action_items = briefing_content.get("completed_action_items", [])
        pending_decisions = briefing_content.get("pending_decisions", [])
        suggested_agenda = briefing_content.get("suggested_agenda", [])

        # Build previous meetings section
        prev_meetings_html = ""
        if previous_meetings:
            prev_meetings_html = "<h3>Previous Meetings with This Group</h3><ul>"
            for meeting in previous_meetings[:3]:
                date = escape(str(meeting.get("date", "")))
                title = escape(str(meeting.get("title", "Untitled")))
                summary = escape(str(meeting.get("executive_summary", ""))[:150]) + "..."
                prev_meetings_html += f"<li><strong>{title}</strong> ({date})<br/><small>{summary}</small></li>"
            prev_meetings_html += "</ul>"

        # Build completed action items section (email intelligence)
        completed_html = ""
        if completed_action_items:
            completed_html = '<h3 style="color: #16a34a;">Done Since Last Meeting</h3><ul style="list-style: none; padding-left: 0;">'
            for item in completed_action_items[:5]:
                task = escape(str(item.get("task", "")))
                assignee = escape(str(item.get("assignee", "Unassigned")))
                evidence = escape(str(item.get("evidence_summary", "")))
                confidence = item.get("confidence", 0)
                confidence_label = "High" if confidence >= 0.8 else "Medium"

                completed_html += (
                    f'<li style="margin-bottom: 12px; padding: 8px; background-color: #f0fdf4; '
                    f'border-left: 3px solid #16a34a; border-radius: 4px;">'
                    f'<span style="text-decoration: line-through; color: #6b7280;">{task}</span> '
                    f'<span style="color: #16a34a; font-weight: bold;">[DONE]</span><br/>'
                    f'<small style="color: #4b5563;">Assigned to: {assignee} | '
                    f'Confidence: {confidence_label}</small><br/>'
                    f'<small style="color: #059669;">Evidence: {evidence}</small>'
                    f'</li>'
                )
            completed_html += "</ul>"

        # Build open action items section
        action_items_html = ""
        if open_action_items:
            action_items_html = '<h3>Still Outstanding</h3><ul style="list-style: none; padding-left: 0;">'
            for item in open_action_items[:5]:
                task = escape(str(item.get("task", "")))
                assignee = escape(str(item.get("assignee", "Unassigned")))
                status = item.get("status", "open")

                if status == "overdue":
                    style = 'color: #dc2626; font-weight: bold;'
                    label = '[OVERDUE]'
                elif status == "in_progress":
                    style = 'color: #d97706;'
                    label = '[IN PROGRESS]'
                else:
                    style = 'color: #333;'
                    label = ''

                evidence_html = ""
                if item.get("evidence_summary"):
                    evidence_html = f'<br/><small style="color: #6b7280;">Note: {escape(str(item["evidence_summary"]))}</small>'

                action_items_html += (
                    f'<li style="margin-bottom: 10px; padding: 8px; '
                    f'border-left: 3px solid {"#dc2626" if status == "overdue" else "#e5e7eb"}; '
                    f'border-radius: 4px;">'
                    f'<span style="{style}">{task} {label}</span><br/>'
                    f'<small style="color: #4b5563;">Assigned to: {assignee}</small>'
                    f'{evidence_html}'
                    f'</li>'
                )
            action_items_html += "</ul>"

        # Build decisions section
        decisions_html = ""
        if pending_decisions:
            decisions_html = "<h3>Pending Decisions</h3><ul>"
            for decision in pending_decisions[:3]:
                text = escape(str(decision.get("decision", "")))
                decisions_html += f"<li>{text}</li>"
            decisions_html += "</ul>"

        # Build agenda section
        agenda_html = ""
        if suggested_agenda:
            agenda_html = "<h3>Suggested Agenda</h3><ol>"
            for item in suggested_agenda:
                agenda_html += f"<li>{escape(str(item))}</li>"
            agenda_html += "</ol>"

        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                h2 {{ color: #2563eb; }}
                h3 {{ color: #1e40af; margin-top: 20px; }}
                ul, ol {{ margin-left: 20px; }}
                li {{ margin-bottom: 10px; }}
                .footer {{ margin-top: 30px; padding-top: 20px; border-top: 1px solid #e5e7eb; font-size: 12px; color: #6b7280; }}
            </style>
        </head>
        <body>
            <div class="container">
                <h2>Meeting Briefing Pack</h2>
                <p>Hi {escape(recipient_name)},</p>
                <p>Your meeting <strong>"{escape(meeting_title)}"</strong> is coming up in 24 hours. Here's your preparation briefing:</p>

                {prev_meetings_html}
                {completed_html}
                {action_items_html}
                {decisions_html}
                {agenda_html}

                <div class="footer">
                    <p>This briefing was automatically generated by WebuildYourAI Meeting Assistant.</p>
                    <p>Powered by <strong>WebuildYourAI</strong> | <a href="https://webuildyourai.com">webuildyourai.com</a></p>
                </div>
            </div>
        </body>
        </html>
        """

        return html

    def _render_briefing_pack_text(
        self,
        recipient_name: str,
        meeting_title: str,
        briefing_content: Dict[str, Any]
    ) -> str:
        """Render briefing pack plain text email"""
        lines = [
            "Meeting Briefing Pack",
            "=" * 50,
            "",
            f"Hi {recipient_name},",
            "",
            f'Your meeting "{meeting_title}" is coming up in 24 hours.',
            "Here's your preparation briefing:",
            ""
        ]

        # Previous meetings
        previous_meetings = briefing_content.get("previous_meetings", [])
        if previous_meetings:
            lines.append("PREVIOUS MEETINGS:")
            for meeting in previous_meetings[:3]:
                title = meeting.get("title", "Untitled")
                date = meeting.get("date", "")
                lines.append(f"- {title} ({date})")
            lines.append("")

        # Completed action items (email intelligence)
        completed_action_items = briefing_content.get("completed_action_items", [])
        if completed_action_items:
            lines.append("DONE SINCE LAST MEETING:")
            for item in completed_action_items[:5]:
                task = item.get("task", "")
                assignee = item.get("assignee", "Unassigned")
                evidence = item.get("evidence_summary", "")
                lines.append(f"  [DONE] {task} (Assigned to: {assignee})")
                if evidence:
                    lines.append(f"         Evidence: {evidence}")
            lines.append("")

        # Open action items
        open_action_items = briefing_content.get("open_action_items", [])
        if open_action_items:
            lines.append("STILL OUTSTANDING:")
            for item in open_action_items[:5]:
                task = item.get("task", "")
                assignee = item.get("assignee", "Unassigned")
                status = item.get("status", "open")
                prefix = "[OVERDUE]" if status == "overdue" else "[IN PROGRESS]" if status == "in_progress" else "-"
                lines.append(f"  {prefix} {task} (Assigned to: {assignee})")
            lines.append("")

        # Pending decisions
        pending_decisions = briefing_content.get("pending_decisions", [])
        if pending_decisions:
            lines.append("PENDING DECISIONS:")
            for decision in pending_decisions[:3]:
                text = decision.get("decision", "")
                lines.append(f"- {text}")
            lines.append("")

        # Suggested agenda
        suggested_agenda = briefing_content.get("suggested_agenda", [])
        if suggested_agenda:
            lines.append("SUGGESTED AGENDA:")
            for i, item in enumerate(suggested_agenda, 1):
                lines.append(f"{i}. {item}")
            lines.append("")

        lines.extend([
            "",
            "---",
            "Powered by WebuildYourAI Meeting Assistant",
            "https://webuildyourai.com"
        ])

        return "\n".join(lines)

    def _render_post_meeting_html(
        self,
        recipient_name: str,
        meeting_title: str,
        summary_content: Dict[str, Any]
    ) -> str:
        """Render post-meeting summary HTML email template"""
        greeting = summary_content.get("greeting", f"Hi {recipient_name},")
        summary = summary_content.get("summary", "")
        decisions = summary_content.get("decisions", [])
        action_items = summary_content.get("action_items", [])
        risks = summary_content.get("risks", [])
        next_steps = summary_content.get("next_steps", [])
        closing = summary_content.get("closing", "Best regards")

        # Build sections
        decisions_html = ""
        if decisions:
            decisions_html = "<h3>🎯 Key Decisions</h3><ul>"
            for decision in decisions:
                decisions_html += f"<li>{decision}</li>"
            decisions_html += "</ul>"

        action_items_html = ""
        if action_items:
            action_items_html = "<h3>✅ Action Items</h3><ul>"
            for item in action_items:
                task = item.get("task", "")
                assignee = item.get("assignee", "Unassigned")
                due_date = item.get("due_date", "")
                due_text = f" (Due: {due_date})" if due_date else ""
                action_items_html += f"<li><strong>{task}</strong> - {assignee}{due_text}</li>"
            action_items_html += "</ul>"

        risks_html = ""
        if risks:
            risks_html = "<h3>⚠️ Risks & Blockers</h3><ul>"
            for risk in risks:
                risks_html += f"<li>{risk}</li>"
            risks_html += "</ul>"

        next_steps_html = ""
        if next_steps:
            next_steps_html = "<h3>🚀 Next Steps</h3><ol>"
            for step in next_steps:
                next_steps_html += f"<li>{step}</li>"
            next_steps_html += "</ol>"

        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                h2 {{ color: #2563eb; }}
                h3 {{ color: #1e40af; margin-top: 20px; }}
                ul, ol {{ margin-left: 20px; }}
                li {{ margin-bottom: 10px; }}
                .summary {{ background-color: #f3f4f6; padding: 15px; border-radius: 5px; margin: 20px 0; }}
                .footer {{ margin-top: 30px; padding-top: 20px; border-top: 1px solid #e5e7eb; font-size: 12px; color: #6b7280; }}
            </style>
        </head>
        <body>
            <div class="container">
                <h2>📧 Meeting Summary: {meeting_title}</h2>
                <p>{greeting}</p>

                <div class="summary">
                    <strong>Executive Summary:</strong><br/>
                    {summary}
                </div>

                {decisions_html}
                {action_items_html}
                {risks_html}
                {next_steps_html}

                <p>{closing}</p>

                <div class="footer">
                    <p>This summary was automatically generated by WebuildYourAI Meeting Assistant.</p>
                    <p>Powered by <strong>WebuildYourAI</strong> | <a href="https://webuildyourai.com">webuildyourai.com</a></p>
                </div>
            </div>
        </body>
        </html>
        """

        return html

    def _render_post_meeting_text(
        self,
        recipient_name: str,
        meeting_title: str,
        summary_content: Dict[str, Any]
    ) -> str:
        """Render post-meeting summary plain text email"""
        greeting = summary_content.get("greeting", f"Hi {recipient_name},")
        summary = summary_content.get("summary", "")
        decisions = summary_content.get("decisions", [])
        action_items = summary_content.get("action_items", [])
        risks = summary_content.get("risks", [])
        next_steps = summary_content.get("next_steps", [])
        closing = summary_content.get("closing", "Best regards")

        lines = [
            f"Meeting Summary: {meeting_title}",
            f"=" * 50,
            f"",
            f"{greeting}",
            f"",
            f"EXECUTIVE SUMMARY:",
            f"{summary}",
            f""
        ]

        if decisions:
            lines.append("KEY DECISIONS:")
            for decision in decisions:
                lines.append(f"- {decision}")
            lines.append("")

        if action_items:
            lines.append("ACTION ITEMS:")
            for item in action_items:
                task = item.get("task", "")
                assignee = item.get("assignee", "Unassigned")
                due_date = item.get("due_date", "")
                due_text = f" (Due: {due_date})" if due_date else ""
                lines.append(f"- {task} - {assignee}{due_text}")
            lines.append("")

        if risks:
            lines.append("RISKS & BLOCKERS:")
            for risk in risks:
                lines.append(f"- {risk}")
            lines.append("")

        if next_steps:
            lines.append("NEXT STEPS:")
            for i, step in enumerate(next_steps, 1):
                lines.append(f"{i}. {step}")
            lines.append("")

        lines.extend([
            f"{closing}",
            "",
            "---",
            "Powered by WebuildYourAI Meeting Assistant",
            "https://webuildyourai.com"
        ])

        return "\n".join(lines)

    def _render_questionnaire_html(
        self,
        recipient_name: str,
        meeting_title: str,
        questionnaire_url: str,
        scheduled_start: str
    ) -> str:
        """Render HTML email for pre-meeting questionnaire"""
        from datetime import datetime
        from html import escape

        try:
            meeting_datetime = datetime.fromisoformat(scheduled_start.replace('Z', '+00:00'))
            formatted_date = meeting_datetime.strftime("%A, %B %d, %Y at %I:%M %p")
        except:
            formatted_date = scheduled_start

        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Pre-Meeting Questionnaire</title>
        </head>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
            <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; margin-bottom: 20px;">
                <h2 style="color: #2563eb; margin-top: 0;">📝 Pre-Meeting Questionnaire</h2>
                <p>Hi {escape(recipient_name)},</p>
                <p>You have an upcoming meeting: <strong>{escape(meeting_title)}</strong></p>
                <p>Scheduled for: <strong>{escape(formatted_date)}</strong></p>
            </div>

            <div style="background-color: #ffffff; padding: 20px; border-left: 4px solid #2563eb; margin-bottom: 20px;">
                <h3 style="margin-top: 0;">Help Us Prepare</h3>
                <p>To make this meeting as productive as possible, please take a few minutes to share:</p>
                <ul>
                    <li>Your desired outcomes for this meeting</li>
                    <li>Any blockers or challenges we should discuss</li>
                    <li>Updates on previous action items</li>
                </ul>
            </div>

            <div style="text-align: center; margin: 30px 0;">
                <a href="{escape(questionnaire_url)}" style="background-color: #2563eb; color: white; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: bold; display: inline-block;">
                    Fill Out Questionnaire
                </a>
            </div>

            <div style="background-color: #f8f9fa; padding: 15px; border-radius: 6px; margin-top: 20px;">
                <p style="font-size: 14px; color: #666; margin: 0;">
                    <strong>Note:</strong> Your responses will help create a focused agenda and ensure we address everyone's priorities.
                </p>
            </div>

            <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 30px 0;">

            <div style="text-align: center; font-size: 12px; color: #6b7280;">
                <p>Powered by <strong>WebuildYourAI Meeting Assistant</strong></p>
                <p><a href="https://webuildyourai.com" style="color: #2563eb; text-decoration: none;">webuildyourai.com</a></p>
            </div>
        </body>
        </html>
        """

    def _render_questionnaire_text(
        self,
        recipient_name: str,
        meeting_title: str,
        questionnaire_url: str,
        scheduled_start: str
    ) -> str:
        """Render plain text email for pre-meeting questionnaire"""
        from datetime import datetime

        try:
            meeting_datetime = datetime.fromisoformat(scheduled_start.replace('Z', '+00:00'))
            formatted_date = meeting_datetime.strftime("%A, %B %d, %Y at %I:%M %p")
        except:
            formatted_date = scheduled_start

        lines = [
            f"PRE-MEETING QUESTIONNAIRE",
            "=" * 50,
            "",
            f"Hi {recipient_name},",
            "",
            f"You have an upcoming meeting: {meeting_title}",
            f"Scheduled for: {formatted_date}",
            "",
            "HELP US PREPARE",
            "-" * 50,
            "",
            "To make this meeting as productive as possible, please take a few minutes to share:",
            "",
            "- Your desired outcomes for this meeting",
            "- Any blockers or challenges we should discuss",
            "- Updates on previous action items",
            "",
            "FILL OUT QUESTIONNAIRE:",
            questionnaire_url,
            "",
            "NOTE: Your responses will help create a focused agenda and ensure we address everyone's priorities.",
            "",
            "---",
            "Powered by WebuildYourAI Meeting Assistant",
            "https://webuildyourai.com"
        ]

        return "\n".join(lines)
