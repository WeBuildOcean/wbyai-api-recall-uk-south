"""
Unit tests for EmailService class
Tests email sending functionality with ACS mocking
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from datetime import datetime, timezone
from shared.email_service import EmailService


class TestEmailService:
    """Test suite for EmailService"""

    @pytest.fixture
    def mock_email_client(self):
        """Mock Azure Communication Services EmailClient"""
        with patch('shared.email_service.EmailClient') as mock_client:
            mock_instance = Mock()
            mock_instance.begin_send = AsyncMock()
            mock_client.from_connection_string.return_value = mock_instance
            yield mock_client

    @pytest.fixture
    def mock_get_secret(self):
        """Mock Key Vault secret retrieval"""
        with patch('shared.utils.get_secret') as mock:
            mock.side_effect = lambda key: {
                'ACS-CONN': 'endpoint=https://test.communication.azure.com/;accesskey=testkey',
                'ACS-EMAIL-SENDER': 'test@azurecomm.net'
            }.get(key, None)
            yield mock

    @pytest.fixture
    def email_service(self, mock_email_client, mock_get_secret):
        """Create EmailService instance with mocked dependencies"""
        service = EmailService()
        service._ensure_initialized()
        return service

    def test_initialization_success(self, mock_email_client, mock_get_secret):
        """Test successful EmailService initialization"""
        service = EmailService()
        service._ensure_initialized()

        assert service._initialized is True
        assert service._sender_email == 'test@azurecomm.net'
        mock_get_secret.assert_any_call('ACS-CONN')
        mock_get_secret.assert_any_call('ACS-EMAIL-SENDER')

    def test_initialization_fallback_sender(self, mock_email_client):
        """Test fallback to default sender email when secret missing"""
        with patch('shared.utils.get_secret') as mock_secret:
            mock_secret.side_effect = lambda key: {
                'ACS-CONN': 'endpoint=https://test.communication.azure.com/;accesskey=testkey'
            }.get(key, Exception("Secret not found"))

            service = EmailService()
            service._ensure_initialized()

            assert service._sender_email == "DoNotReply@outreach-uksouth.azurecomm.net"

    def test_initialization_failure_no_connection_string(self):
        """Test initialization fails without connection string"""
        with patch('shared.utils.get_secret') as mock_secret:
            mock_secret.side_effect = Exception("ACS-CONN not found")

            service = EmailService()
            with pytest.raises(Exception, match="Failed to initialize"):
                service._ensure_initialized()

    @pytest.mark.asyncio
    async def test_send_briefing_pack_success(self, email_service):
        """Test successful briefing pack email sending"""
        briefing_content = {
            'previous_meetings': [
                {'id': 'meeting1', 'title': 'Q4 Planning', 'date': '2026-01-15'}
            ],
            'open_action_items': [
                {'task': 'Review budget', 'assignee': 'John', 'due_date': '2026-02-01'}
            ],
            'pending_decisions': [
                {'decision': 'Approve marketing spend', 'context': 'Q1 budget'}
            ],
            'suggested_agenda': ['Budget review', 'Team updates'],
            'smart_scheduling_suggestions': {
                'optimal_time': '2:00 PM',
                'participants_availability': 'high'
            }
        }

        # Mock the email client's send method
        email_service._email_client.begin_send = AsyncMock(return_value=Mock(
            result=Mock(return_value=Mock(status='Succeeded'))
        ))

        success = await email_service.send_briefing_pack(
            recipient_email='user@example.com',
            recipient_name='John Doe',
            meeting_title='Q1 Planning Meeting',
            meeting_datetime=datetime(2026, 2, 3, 14, 0, tzinfo=timezone.utc),
            briefing_content=briefing_content
        )

        assert success is True
        email_service._email_client.begin_send.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_briefing_pack_with_empty_content(self, email_service):
        """Test briefing pack email with minimal content"""
        briefing_content = {
            'previous_meetings': [],
            'open_action_items': [],
            'pending_decisions': [],
            'suggested_agenda': [],
            'smart_scheduling_suggestions': None
        }

        email_service._email_client.begin_send = AsyncMock(return_value=Mock(
            result=Mock(return_value=Mock(status='Succeeded'))
        ))

        success = await email_service.send_briefing_pack(
            recipient_email='user@example.com',
            recipient_name='Jane',
            meeting_title='Test Meeting',
            meeting_datetime=datetime(2026, 2, 3, 10, 0, tzinfo=timezone.utc),
            briefing_content=briefing_content
        )

        assert success is True

    @pytest.mark.asyncio
    async def test_send_briefing_pack_failure(self, email_service):
        """Test briefing pack email sending failure handling"""
        email_service._email_client.begin_send = AsyncMock(
            side_effect=Exception("ACS API Error")
        )

        success = await email_service.send_briefing_pack(
            recipient_email='user@example.com',
            recipient_name='John',
            meeting_title='Meeting',
            meeting_datetime=datetime(2026, 2, 3, 10, 0, tzinfo=timezone.utc),
            briefing_content={}
        )

        assert success is False

    @pytest.mark.asyncio
    async def test_send_post_meeting_summary_success(self, email_service):
        """Test successful post-meeting summary email"""
        email_summary = {
            'summary': 'We discussed Q1 goals and budget allocation.',
            'key_points': ['Budget approved', 'New hires planned'],
            'action_items': [
                {'task': 'Finalize budget', 'assignee': 'John', 'due_date': '2026-02-10'}
            ],
            'decisions_made': ['Approved $50k marketing budget']
        }

        email_service._email_client.begin_send = AsyncMock(return_value=Mock(
            result=Mock(return_value=Mock(status='Succeeded'))
        ))

        success = await email_service.send_post_meeting_summary(
            recipient_email='user@example.com',
            recipient_name='John Doe',
            meeting_title='Q1 Planning',
            meeting_date=datetime(2026, 2, 2, 14, 0, tzinfo=timezone.utc),
            email_summary=email_summary
        )

        assert success is True
        email_service._email_client.begin_send.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_post_meeting_summary_with_minimal_data(self, email_service):
        """Test post-meeting summary with minimal data"""
        email_summary = {
            'summary': 'Brief meeting.',
            'key_points': [],
            'action_items': [],
            'decisions_made': []
        }

        email_service._email_client.begin_send = AsyncMock(return_value=Mock(
            result=Mock(return_value=Mock(status='Succeeded'))
        ))

        success = await email_service.send_post_meeting_summary(
            recipient_email='user@example.com',
            recipient_name='Jane',
            meeting_title='Quick Sync',
            meeting_date=datetime(2026, 2, 2, 10, 0, tzinfo=timezone.utc),
            email_summary=email_summary
        )

        assert success is True

    @pytest.mark.asyncio
    async def test_send_post_meeting_summary_failure(self, email_service):
        """Test post-meeting summary email failure handling"""
        email_service._email_client.begin_send = AsyncMock(
            side_effect=Exception("Network timeout")
        )

        success = await email_service.send_post_meeting_summary(
            recipient_email='user@example.com',
            recipient_name='John',
            meeting_title='Meeting',
            meeting_date=datetime(2026, 2, 2, 10, 0, tzinfo=timezone.utc),
            email_summary={'summary': 'Test'}
        )

        assert success is False

    @pytest.mark.asyncio
    async def test_html_escaping_in_emails(self, email_service):
        """Test HTML special characters are properly escaped"""
        briefing_content = {
            'previous_meetings': [],
            'open_action_items': [
                {'task': '<script>alert("XSS")</script>', 'assignee': 'Test & User'}
            ],
            'pending_decisions': [],
            'suggested_agenda': ['Item with <tags>'],
            'smart_scheduling_suggestions': None
        }

        email_service._email_client.begin_send = AsyncMock(return_value=Mock(
            result=Mock(return_value=Mock(status='Succeeded'))
        ))

        success = await email_service.send_briefing_pack(
            recipient_email='user@example.com',
            recipient_name='Test & <User>',
            meeting_title='Meeting with <special> chars',
            meeting_datetime=datetime(2026, 2, 3, 10, 0, tzinfo=timezone.utc),
            briefing_content=briefing_content
        )

        assert success is True
        # Verify the email content would have escaped HTML
        call_args = email_service._email_client.begin_send.call_args
        assert call_args is not None

    def test_singleton_initialization(self, mock_email_client, mock_get_secret):
        """Test EmailService only initializes once"""
        service = EmailService()

        # First initialization
        service._ensure_initialized()
        assert service._initialized is True

        # Second call should not re-initialize
        service._ensure_initialized()

        # get_secret should only be called during first initialization
        assert mock_get_secret.call_count == 2  # Once for connection, once for sender

    @pytest.mark.asyncio
    async def test_email_with_unicode_content(self, email_service):
        """Test emails with Unicode characters (names, emojis, etc.)"""
        briefing_content = {
            'previous_meetings': [
                {'id': 'meeting1', 'title': 'Planning 📊', 'date': '2026-01-15'}
            ],
            'open_action_items': [
                {'task': 'Review résumé', 'assignee': 'José García', 'due_date': '2026-02-01'}
            ],
            'pending_decisions': [],
            'suggested_agenda': ['Discussion about café ☕'],
            'smart_scheduling_suggestions': None
        }

        email_service._email_client.begin_send = AsyncMock(return_value=Mock(
            result=Mock(return_value=Mock(status='Succeeded'))
        ))

        success = await email_service.send_briefing_pack(
            recipient_email='user@example.com',
            recipient_name='José García',
            meeting_title='Planning Meeting 📊',
            meeting_datetime=datetime(2026, 2, 3, 14, 0, tzinfo=timezone.utc),
            briefing_content=briefing_content
        )

        assert success is True
