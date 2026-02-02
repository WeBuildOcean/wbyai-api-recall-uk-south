"""
Integration tests for recall_send_briefing_packs timer function
Tests scheduled briefing pack delivery
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timezone, timedelta
import json
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))


class TestRecallSendBriefingPacks:
    """Integration tests for briefing pack timer function"""

    @pytest.fixture
    def mock_timer_request(self):
        """Mock Azure Functions TimerRequest"""
        timer = Mock()
        timer.past_due = False
        return timer

    @pytest.fixture
    def mock_cosmos_containers(self):
        """Mock Cosmos DB containers"""
        with patch('shared.utils.get_cosmos_container') as mock:
            meetings_container = Mock()
            settings_container = Mock()
            prep_container = Mock()
            delivery_container = Mock()

            mock.side_effect = lambda name: {
                'recall-meetings': meetings_container,
                'recall-settings': settings_container,
                'recall-meeting-prep': prep_container,
                'recall-email-delivery': delivery_container
            }.get(name)

            yield {
                'meetings': meetings_container,
                'settings': settings_container,
                'prep': prep_container,
                'delivery': delivery_container
            }

    @pytest.fixture
    def mock_meeting_prep_service(self):
        """Mock MeetingPrepService"""
        with patch('recall_send_briefing_packs.MeetingPrepService') as mock:
            instance = Mock()
            instance.generate_briefing_pack = AsyncMock(return_value={
                'previous_meetings': [],
                'open_action_items': [{'task': 'Test task'}],
                'pending_decisions': [],
                'suggested_agenda': ['Agenda item 1', 'Agenda item 2'],
                'smart_scheduling_suggestions': {'recommendation': 'Good time'}
            })
            instance.save_briefing_pack = AsyncMock()
            mock.return_value = instance
            yield instance

    @pytest.fixture
    def mock_email_service(self):
        """Mock EmailService"""
        with patch('recall_send_briefing_packs.EmailService') as mock:
            instance = Mock()
            instance.send_briefing_pack = AsyncMock(return_value=True)
            mock.return_value = instance
            yield instance

    @pytest.mark.asyncio
    async def test_sends_briefing_for_upcoming_meetings(
        self,
        mock_timer_request,
        mock_cosmos_containers,
        mock_meeting_prep_service,
        mock_email_service
    ):
        """Test sends briefing packs for meetings 24-30 hours in the future"""
        # Mock upcoming meetings in the time window
        now = datetime.now(timezone.utc)
        meeting_time = now + timedelta(hours=26)

        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting123',
                'primary_user_id': 'user1@example.com',
                'scheduled_start': meeting_time.isoformat(),
                'title': 'Team Sync',
                'participants': ['user1@example.com', 'user2@example.com'],
                'status': 'scheduled'
            }
        ])

        # Mock user settings with meeting_prep enabled
        mock_cosmos_containers['settings'].read_item = Mock(return_value={
            'user_id': 'user1@example.com',
            'settings': {
                'meeting_prep': {
                    'enabled': True,
                    'briefing_timing_hours': 24,
                    'email_notifications': True
                }
            }
        })

        # Mock delivery tracking (not already sent)
        from azure.cosmos.exceptions import CosmosResourceNotFoundError
        mock_cosmos_containers['delivery'].read_item = Mock(
            side_effect=CosmosResourceNotFoundError(message="Not found")
        )
        mock_cosmos_containers['delivery'].upsert_item = Mock()

        # Import and run the function
        from recall_send_briefing_packs import main

        await main(mock_timer_request)

        # Verify briefing pack was generated
        mock_meeting_prep_service.generate_briefing_pack.assert_called_once()

        # Verify email was sent
        mock_email_service.send_briefing_pack.assert_called_once()

        # Verify delivery was tracked
        assert mock_cosmos_containers['delivery'].upsert_item.called

    @pytest.mark.asyncio
    async def test_skips_meetings_outside_time_window(
        self,
        mock_timer_request,
        mock_cosmos_containers,
        mock_meeting_prep_service,
        mock_email_service
    ):
        """Test skips meetings outside 24-30 hour window"""
        now = datetime.now(timezone.utc)

        # Meetings outside the window
        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting1',
                'scheduled_start': (now + timedelta(hours=20)).isoformat(),  # Too soon
                'status': 'scheduled'
            },
            {
                'id': 'meeting2',
                'scheduled_start': (now + timedelta(hours=35)).isoformat(),  # Too far
                'status': 'scheduled'
            }
        ])

        from recall_send_briefing_packs import main
        await main(mock_timer_request)

        # Should not send any emails
        mock_email_service.send_briefing_pack.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_when_meeting_prep_disabled(
        self,
        mock_timer_request,
        mock_cosmos_containers,
        mock_meeting_prep_service,
        mock_email_service
    ):
        """Test skips sending when user has meeting_prep disabled"""
        now = datetime.now(timezone.utc)
        meeting_time = now + timedelta(hours=26)

        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting123',
                'primary_user_id': 'user1@example.com',
                'scheduled_start': meeting_time.isoformat(),
                'title': 'Team Sync',
                'participants': ['user1@example.com'],
                'status': 'scheduled'
            }
        ])

        # Mock user settings with meeting_prep disabled
        mock_cosmos_containers['settings'].read_item = Mock(return_value={
            'user_id': 'user1@example.com',
            'settings': {
                'meeting_prep': {
                    'enabled': False
                }
            }
        })

        from recall_send_briefing_packs import main
        await main(mock_timer_request)

        # Should not send email
        mock_email_service.send_briefing_pack.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_already_sent_briefings(
        self,
        mock_timer_request,
        mock_cosmos_containers,
        mock_meeting_prep_service,
        mock_email_service
    ):
        """Test skips sending if briefing already sent"""
        now = datetime.now(timezone.utc)
        meeting_time = now + timedelta(hours=26)

        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting123',
                'primary_user_id': 'user1@example.com',
                'scheduled_start': meeting_time.isoformat(),
                'title': 'Team Sync',
                'participants': ['user1@example.com'],
                'status': 'scheduled'
            }
        ])

        mock_cosmos_containers['settings'].read_item = Mock(return_value={
            'user_id': 'user1@example.com',
            'settings': {
                'meeting_prep': {
                    'enabled': True,
                    'email_notifications': True
                }
            }
        })

        # Mock delivery tracking showing already sent
        mock_cosmos_containers['delivery'].read_item = Mock(return_value={
            'id': 'briefing_meeting123',
            'sent_at': now.isoformat(),
            'status': 'delivered'
        })

        from recall_send_briefing_packs import main
        await main(mock_timer_request)

        # Should not send duplicate email
        mock_email_service.send_briefing_pack.assert_not_called()

    @pytest.mark.asyncio
    async def test_continues_on_individual_meeting_failure(
        self,
        mock_timer_request,
        mock_cosmos_containers,
        mock_meeting_prep_service,
        mock_email_service
    ):
        """Test continues processing other meetings if one fails"""
        now = datetime.now(timezone.utc)
        meeting_time = now + timedelta(hours=26)

        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting1',
                'primary_user_id': 'user1@example.com',
                'scheduled_start': meeting_time.isoformat(),
                'title': 'Meeting 1',
                'participants': ['user1@example.com'],
                'status': 'scheduled'
            },
            {
                'id': 'meeting2',
                'primary_user_id': 'user2@example.com',
                'scheduled_start': meeting_time.isoformat(),
                'title': 'Meeting 2',
                'participants': ['user2@example.com'],
                'status': 'scheduled'
            }
        ])

        # First meeting settings found, second raises exception
        mock_cosmos_containers['settings'].read_item = Mock(
            side_effect=[
                {
                    'user_id': 'user1@example.com',
                    'settings': {'meeting_prep': {'enabled': True, 'email_notifications': True}}
                },
                Exception("Settings not found")
            ]
        )

        from azure.cosmos.exceptions import CosmosResourceNotFoundError
        mock_cosmos_containers['delivery'].read_item = Mock(
            side_effect=CosmosResourceNotFoundError(message="Not found")
        )
        mock_cosmos_containers['delivery'].upsert_item = Mock()

        from recall_send_briefing_packs import main
        await main(mock_timer_request)

        # Should send at least one email (for meeting1)
        assert mock_email_service.send_briefing_pack.call_count >= 1

    @pytest.mark.asyncio
    async def test_uses_default_settings_when_not_found(
        self,
        mock_timer_request,
        mock_cosmos_containers,
        mock_meeting_prep_service,
        mock_email_service
    ):
        """Test uses default settings when user settings not found"""
        now = datetime.now(timezone.utc)
        meeting_time = now + timedelta(hours=26)

        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting123',
                'primary_user_id': 'user1@example.com',
                'scheduled_start': meeting_time.isoformat(),
                'title': 'Team Sync',
                'participants': ['user1@example.com'],
                'status': 'scheduled'
            }
        ])

        # Settings not found
        mock_cosmos_containers['settings'].read_item = Mock(
            side_effect=Exception("Not found")
        )

        from azure.cosmos.exceptions import CosmosResourceNotFoundError
        mock_cosmos_containers['delivery'].read_item = Mock(
            side_effect=CosmosResourceNotFoundError(message="Not found")
        )
        mock_cosmos_containers['delivery'].upsert_item = Mock()

        from recall_send_briefing_packs import main
        await main(mock_timer_request)

        # Should still send email with defaults (enabled=True)
        mock_email_service.send_briefing_pack.assert_called_once()

    @pytest.mark.asyncio
    async def test_handles_email_sending_failure_gracefully(
        self,
        mock_timer_request,
        mock_cosmos_containers,
        mock_meeting_prep_service,
        mock_email_service
    ):
        """Test handles email sending failures gracefully"""
        now = datetime.now(timezone.utc)
        meeting_time = now + timedelta(hours=26)

        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting123',
                'primary_user_id': 'user1@example.com',
                'scheduled_start': meeting_time.isoformat(),
                'title': 'Team Sync',
                'participants': ['user1@example.com'],
                'status': 'scheduled'
            }
        ])

        mock_cosmos_containers['settings'].read_item = Mock(return_value={
            'user_id': 'user1@example.com',
            'settings': {'meeting_prep': {'enabled': True, 'email_notifications': True}}
        })

        from azure.cosmos.exceptions import CosmosResourceNotFoundError
        mock_cosmos_containers['delivery'].read_item = Mock(
            side_effect=CosmosResourceNotFoundError(message="Not found")
        )
        mock_cosmos_containers['delivery'].upsert_item = Mock()

        # Email sending fails
        mock_email_service.send_briefing_pack = AsyncMock(return_value=False)

        from recall_send_briefing_packs import main

        # Should not raise exception
        await main(mock_timer_request)

        # Should still track the attempt
        assert mock_cosmos_containers['delivery'].upsert_item.called
