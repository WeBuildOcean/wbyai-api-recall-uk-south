"""
Unit tests for email_helpers module
Tests post-meeting email orchestration and personalization
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timezone
from shared.email_helpers import (
    personalize_email_summary,
    send_post_meeting_emails
)


class TestPersonalizeEmailSummary:
    """Test suite for email summary personalization"""

    def test_personalize_with_matching_action_items(self):
        """Test personalization filters action items for specific participant"""
        summary = {
            'summary': 'Meeting about project updates.',
            'action_items': [
                {'task': 'Update docs', 'assignee': 'john@example.com', 'due_date': '2026-02-10'},
                {'task': 'Review code', 'assignee': 'jane@example.com', 'due_date': '2026-02-15'},
                {'task': 'Test feature', 'assignee': 'john@example.com', 'due_date': '2026-02-20'}
            ],
            'decisions_made': ['Approved feature X'],
            'key_points': ['Progress on milestone 1']
        }

        personalized = personalize_email_summary(
            summary=summary,
            participant_email='john@example.com',
            participant_name='John Doe',
            should_personalize=True
        )

        assert len(personalized['action_items']) == 2
        assert all(item['assignee'] == 'john@example.com' for item in personalized['action_items'])
        assert personalized['summary'] == summary['summary']
        assert personalized['decisions_made'] == summary['decisions_made']

    def test_personalize_by_name_match(self):
        """Test action item filtering by participant name"""
        summary = {
            'summary': 'Team sync.',
            'action_items': [
                {'task': 'Task 1', 'assignee': 'John Doe', 'due_date': '2026-02-10'},
                {'task': 'Task 2', 'assignee': 'Jane Smith', 'due_date': '2026-02-15'},
                {'task': 'Task 3', 'assignee': 'John', 'due_date': '2026-02-20'}
            ],
            'decisions_made': [],
            'key_points': []
        }

        personalized = personalize_email_summary(
            summary=summary,
            participant_email='john@example.com',
            participant_name='John Doe',
            should_personalize=True
        )

        # Should match both "John Doe" and "John"
        assert len(personalized['action_items']) == 2

    def test_no_personalization_when_disabled(self):
        """Test returns full summary when personalization disabled"""
        summary = {
            'summary': 'Meeting.',
            'action_items': [
                {'task': 'Task 1', 'assignee': 'john@example.com'},
                {'task': 'Task 2', 'assignee': 'jane@example.com'},
                {'task': 'Task 3', 'assignee': 'bob@example.com'}
            ],
            'decisions_made': [],
            'key_points': []
        }

        personalized = personalize_email_summary(
            summary=summary,
            participant_email='john@example.com',
            participant_name='John Doe',
            should_personalize=False
        )

        assert len(personalized['action_items']) == 3
        assert personalized == summary

    def test_no_action_items_in_summary(self):
        """Test personalization when no action items exist"""
        summary = {
            'summary': 'Brief discussion.',
            'action_items': [],
            'decisions_made': ['Decision 1'],
            'key_points': ['Point 1']
        }

        personalized = personalize_email_summary(
            summary=summary,
            participant_email='john@example.com',
            participant_name='John',
            should_personalize=True
        )

        assert personalized['action_items'] == []
        assert personalized['summary'] == summary['summary']

    def test_missing_action_items_key(self):
        """Test handling when action_items key is missing"""
        summary = {
            'summary': 'Meeting summary.',
            'decisions_made': ['Decision 1']
        }

        personalized = personalize_email_summary(
            summary=summary,
            participant_email='john@example.com',
            participant_name='John',
            should_personalize=True
        )

        assert 'action_items' in personalized
        assert personalized['action_items'] == []

    def test_case_insensitive_matching(self):
        """Test action item matching is case-insensitive"""
        summary = {
            'summary': 'Meeting.',
            'action_items': [
                {'task': 'Task 1', 'assignee': 'JOHN@EXAMPLE.COM', 'due_date': '2026-02-10'},
                {'task': 'Task 2', 'assignee': 'jane@example.com', 'due_date': '2026-02-15'}
            ],
            'decisions_made': []
        }

        personalized = personalize_email_summary(
            summary=summary,
            participant_email='john@example.com',
            participant_name='John',
            should_personalize=True
        )

        assert len(personalized['action_items']) == 1


class TestSendPostMeetingEmails:
    """Test suite for post-meeting email orchestration"""

    @pytest.fixture
    def mock_email_service(self):
        """Mock EmailService"""
        with patch('shared.email_helpers.EmailService') as mock:
            instance = Mock()
            instance.send_post_meeting_summary = AsyncMock(return_value=True)
            mock.return_value = instance
            yield instance

    @pytest.fixture
    def mock_cosmos_container(self):
        """Mock Cosmos DB container"""
        with patch('shared.email_helpers.get_cosmos_container') as mock:
            container = Mock()
            container.read_item = Mock(return_value={
                'user_id': 'user1@example.com',
                'settings': {
                    'post_meeting_emails': {
                        'enabled': True,
                        'send_to_all_participants': True,
                        'personalize_action_items': True
                    }
                }
            })
            container.upsert_item = Mock()
            mock.return_value = container
            yield container

    @pytest.mark.asyncio
    async def test_send_to_all_participants_success(self, mock_email_service, mock_cosmos_container):
        """Test sending emails to all participants successfully"""
        participants = [
            {'email': 'user1@example.com', 'name': 'User One'},
            {'email': 'user2@example.com', 'name': 'User Two'},
            {'email': 'user3@example.com', 'name': 'User Three'}
        ]

        email_summary = {
            'summary': 'Meeting summary',
            'action_items': [
                {'task': 'Task 1', 'assignee': 'user1@example.com'},
                {'task': 'Task 2', 'assignee': 'user2@example.com'}
            ],
            'decisions_made': ['Decision 1']
        }

        await send_post_meeting_emails(
            meeting_id='meeting123',
            participants=participants,
            email_summary=email_summary,
            meeting_title='Team Sync'
        )

        # Should send 3 emails
        assert mock_email_service.send_post_meeting_summary.call_count == 3

    @pytest.mark.asyncio
    async def test_skip_participant_without_email(self, mock_email_service, mock_cosmos_container):
        """Test skips participants without email addresses"""
        participants = [
            {'email': 'user1@example.com', 'name': 'User One'},
            {'name': 'User Two'},  # Missing email
            {'email': '', 'name': 'User Three'}  # Empty email
        ]

        email_summary = {
            'summary': 'Meeting summary',
            'action_items': [],
            'decisions_made': []
        }

        await send_post_meeting_emails(
            meeting_id='meeting123',
            participants=participants,
            email_summary=email_summary,
            meeting_title='Team Meeting'
        )

        # Should only send 1 email (to user1)
        assert mock_email_service.send_post_meeting_summary.call_count == 1

    @pytest.mark.asyncio
    async def test_personalization_enabled(self, mock_email_service, mock_cosmos_container):
        """Test action items are personalized when enabled"""
        participants = [
            {'email': 'user1@example.com', 'name': 'User One'}
        ]

        email_summary = {
            'summary': 'Meeting.',
            'action_items': [
                {'task': 'Task 1', 'assignee': 'user1@example.com'},
                {'task': 'Task 2', 'assignee': 'user2@example.com'}
            ],
            'decisions_made': []
        }

        await send_post_meeting_emails(
            meeting_id='meeting123',
            participants=participants,
            email_summary=email_summary,
            meeting_title='Meeting'
        )

        # Verify the email summary was personalized
        call_args = mock_email_service.send_post_meeting_summary.call_args
        personalized_summary = call_args[1]['email_summary']

        # Should only have 1 action item (filtered for user1)
        assert len(personalized_summary['action_items']) == 1
        assert personalized_summary['action_items'][0]['assignee'] == 'user1@example.com'

    @pytest.mark.asyncio
    async def test_personalization_disabled(self, mock_email_service, mock_cosmos_container):
        """Test action items not personalized when setting disabled"""
        mock_cosmos_container.read_item = Mock(return_value={
            'user_id': 'user1@example.com',
            'settings': {
                'post_meeting_emails': {
                    'enabled': True,
                    'send_to_all_participants': True,
                    'personalize_action_items': False
                }
            }
        })

        participants = [
            {'email': 'user1@example.com', 'name': 'User One'}
        ]

        email_summary = {
            'summary': 'Meeting.',
            'action_items': [
                {'task': 'Task 1', 'assignee': 'user1@example.com'},
                {'task': 'Task 2', 'assignee': 'user2@example.com'}
            ],
            'decisions_made': []
        }

        await send_post_meeting_emails(
            meeting_id='meeting123',
            participants=participants,
            email_summary=email_summary,
            meeting_title='Meeting'
        )

        call_args = mock_email_service.send_post_meeting_summary.call_args
        personalized_summary = call_args[1]['email_summary']

        # Should have all action items (not personalized)
        assert len(personalized_summary['action_items']) == 2

    @pytest.mark.asyncio
    async def test_email_delivery_tracking(self, mock_email_service, mock_cosmos_container):
        """Test email delivery is tracked in Cosmos DB"""
        participants = [
            {'email': 'user1@example.com', 'name': 'User One'}
        ]

        email_summary = {
            'summary': 'Meeting summary',
            'action_items': [],
            'decisions_made': []
        }

        await send_post_meeting_emails(
            meeting_id='meeting123',
            participants=participants,
            email_summary=email_summary,
            meeting_title='Meeting'
        )

        # Verify delivery tracking was stored
        assert mock_cosmos_container.upsert_item.called

    @pytest.mark.asyncio
    async def test_continues_on_individual_email_failure(self, mock_email_service, mock_cosmos_container):
        """Test continues sending to other participants if one fails"""
        participants = [
            {'email': 'user1@example.com', 'name': 'User One'},
            {'email': 'user2@example.com', 'name': 'User Two'},
            {'email': 'user3@example.com', 'name': 'User Three'}
        ]

        # First email fails, others succeed
        mock_email_service.send_post_meeting_summary = AsyncMock(
            side_effect=[False, True, True]
        )

        email_summary = {
            'summary': 'Meeting summary',
            'action_items': [],
            'decisions_made': []
        }

        await send_post_meeting_emails(
            meeting_id='meeting123',
            participants=participants,
            email_summary=email_summary,
            meeting_title='Meeting'
        )

        # Should attempt all 3 emails
        assert mock_email_service.send_post_meeting_summary.call_count == 3

    @pytest.mark.asyncio
    async def test_uses_default_settings_when_not_found(self, mock_email_service, mock_cosmos_container):
        """Test uses default settings when user settings not found"""
        mock_cosmos_container.read_item = Mock(side_effect=Exception("Not found"))

        participants = [
            {'email': 'user1@example.com', 'name': 'User One'}
        ]

        email_summary = {
            'summary': 'Meeting summary',
            'action_items': [],
            'decisions_made': []
        }

        # Should not raise exception
        await send_post_meeting_emails(
            meeting_id='meeting123',
            participants=participants,
            email_summary=email_summary,
            meeting_title='Meeting'
        )

        # Should still send email with default settings
        assert mock_email_service.send_post_meeting_summary.call_count == 1
