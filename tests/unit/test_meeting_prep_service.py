"""
Unit tests for MeetingPrepService
Tests briefing pack generation, historical analysis, and AI agenda generation
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timezone, timedelta
from shared.meeting_prep_service import MeetingPrepService
from shared.models import BriefingPackContent


class TestMeetingPrepService:
    """Test suite for MeetingPrepService"""

    @pytest.fixture
    def mock_cosmos_containers(self):
        """Mock Cosmos DB containers"""
        with patch('shared.meeting_prep_service.get_cosmos_container') as mock:
            meetings_container = Mock()
            prep_container = Mock()

            mock.side_effect = lambda name: {
                'recall-meetings': meetings_container,
                'recall-meeting-prep': prep_container
            }.get(name)

            yield {
                'meetings': meetings_container,
                'prep': prep_container
            }

    @pytest.fixture
    def mock_openai_client(self):
        """Mock OpenAI client"""
        with patch('shared.meeting_prep_service.get_openai_client') as mock:
            client = Mock()
            chat = Mock()
            completions = Mock()

            # Mock chat completion response
            response = Mock()
            response.choices = [
                Mock(message=Mock(content='["Agenda item 1", "Agenda item 2", "Agenda item 3"]'))
            ]

            completions.create = AsyncMock(return_value=response)
            chat.completions = completions
            client.chat = chat

            mock.return_value = client
            yield client

    @pytest.fixture
    def service(self, mock_cosmos_containers, mock_openai_client):
        """Create MeetingPrepService instance"""
        return MeetingPrepService()

    @pytest.mark.asyncio
    async def test_find_similar_meetings_by_participants(self, service, mock_cosmos_containers):
        """Test finding similar meetings based on participant overlap"""
        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting1',
                'title': 'Q4 Planning',
                'participants': ['john@example.com', 'jane@example.com'],
                'scheduled_start': '2026-01-15T10:00:00Z',
                'status': 'completed'
            },
            {
                'id': 'meeting2',
                'title': 'Budget Review',
                'participants': ['john@example.com', 'bob@example.com'],
                'scheduled_start': '2026-01-20T14:00:00Z',
                'status': 'completed'
            }
        ])

        participants = ['john@example.com', 'jane@example.com']
        meetings = await service._find_similar_meetings(
            participants=participants,
            exclude_meeting_id='meeting3',
            limit=5
        )

        assert len(meetings) == 2
        assert meetings[0]['id'] == 'meeting1'

    @pytest.mark.asyncio
    async def test_find_similar_meetings_excludes_current(self, service, mock_cosmos_containers):
        """Test excludes current meeting from similar meetings"""
        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting1',
                'title': 'Meeting 1',
                'participants': ['john@example.com'],
                'scheduled_start': '2026-01-15T10:00:00Z',
                'status': 'completed'
            },
            {
                'id': 'meeting2',
                'title': 'Meeting 2',
                'participants': ['john@example.com'],
                'scheduled_start': '2026-01-20T14:00:00Z',
                'status': 'completed'
            }
        ])

        meetings = await service._find_similar_meetings(
            participants=['john@example.com'],
            exclude_meeting_id='meeting1',
            limit=5
        )

        # Should only have meeting2 (meeting1 excluded)
        assert len(meetings) == 1
        assert meetings[0]['id'] == 'meeting2'

    @pytest.mark.asyncio
    async def test_aggregate_open_action_items(self, service):
        """Test aggregating open action items from previous meetings"""
        previous_meetings = [
            {
                'id': 'meeting1',
                'analysis': {
                    'action_items_json': {
                        'action_items': [
                            {'task': 'Task 1', 'assignee': 'John', 'status': 'open', 'due_date': '2026-02-10'},
                            {'task': 'Task 2', 'assignee': 'Jane', 'status': 'completed', 'due_date': '2026-01-30'}
                        ]
                    }
                }
            },
            {
                'id': 'meeting2',
                'analysis': {
                    'action_items_json': {
                        'action_items': [
                            {'task': 'Task 3', 'assignee': 'Bob', 'status': 'open', 'due_date': '2026-02-15'}
                        ]
                    }
                }
            }
        ]

        action_items = await service._aggregate_open_action_items(previous_meetings)

        # Should only include open items
        assert len(action_items) == 2
        assert all(item['status'] == 'open' for item in action_items)

    @pytest.mark.asyncio
    async def test_aggregate_action_items_handles_missing_data(self, service):
        """Test handles meetings without action items gracefully"""
        previous_meetings = [
            {'id': 'meeting1', 'analysis': {}},
            {'id': 'meeting2'},
            {
                'id': 'meeting3',
                'analysis': {
                    'action_items_json': {
                        'action_items': [
                            {'task': 'Task 1', 'assignee': 'John', 'status': 'open'}
                        ]
                    }
                }
            }
        ]

        action_items = await service._aggregate_open_action_items(previous_meetings)

        assert len(action_items) == 1

    @pytest.mark.asyncio
    async def test_extract_pending_decisions(self, service):
        """Test extracting pending decisions from previous meetings"""
        previous_meetings = [
            {
                'id': 'meeting1',
                'analysis': {
                    'decisions_json': {
                        'decisions': [
                            {'decision': 'Approve budget', 'status': 'pending', 'context': 'Q1 budget'},
                            {'decision': 'Hire engineer', 'status': 'approved', 'context': 'Team expansion'}
                        ]
                    }
                }
            },
            {
                'id': 'meeting2',
                'analysis': {
                    'decisions_json': {
                        'decisions': [
                            {'decision': 'Choose vendor', 'status': 'pending', 'context': 'Cloud provider'}
                        ]
                    }
                }
            }
        ]

        decisions = await service._extract_pending_decisions(previous_meetings)

        # Should only include pending decisions
        assert len(decisions) == 2
        assert all(d['status'] == 'pending' for d in decisions)

    @pytest.mark.asyncio
    async def test_generate_suggested_agenda_with_openai(self, service, mock_openai_client):
        """Test AI-generated agenda suggestions using OpenAI"""
        previous_meetings = [
            {
                'id': 'meeting1',
                'title': 'Q4 Review',
                'analysis': {'summary_json': {'summary': 'Discussed Q4 performance'}}
            }
        ]

        open_action_items = [
            {'task': 'Review budget', 'assignee': 'John'}
        ]

        pending_decisions = [
            {'decision': 'Approve Q1 plan', 'context': 'Strategic planning'}
        ]

        agenda = await service._generate_suggested_agenda(
            previous_meetings=previous_meetings,
            open_action_items=open_action_items,
            pending_decisions=pending_decisions
        )

        assert isinstance(agenda, list)
        assert len(agenda) > 0
        mock_openai_client.chat.completions.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_suggested_agenda_fallback_on_error(self, service, mock_openai_client):
        """Test falls back to generic agenda when OpenAI fails"""
        mock_openai_client.chat.completions.create = AsyncMock(
            side_effect=Exception("OpenAI API error")
        )

        agenda = await service._generate_suggested_agenda(
            previous_meetings=[],
            open_action_items=[{'task': 'Task 1'}],
            pending_decisions=[{'decision': 'Decision 1'}]
        )

        assert isinstance(agenda, list)
        assert len(agenda) > 0
        # Should have generic agenda items
        assert any('action items' in item.lower() for item in agenda)

    @pytest.mark.asyncio
    async def test_analyze_smart_scheduling(self, service, mock_cosmos_containers):
        """Test smart scheduling analysis"""
        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'scheduled_start': '2026-01-15T14:00:00Z',
                'duration_minutes': 60
            },
            {
                'scheduled_start': '2026-01-16T14:00:00Z',
                'duration_minutes': 45
            },
            {
                'scheduled_start': '2026-01-17T10:00:00Z',
                'duration_minutes': 30
            }
        ])

        scheduled_start = datetime(2026, 2, 3, 14, 0, tzinfo=timezone.utc)
        suggestions = await service._analyze_smart_scheduling(
            participants=['john@example.com', 'jane@example.com'],
            scheduled_start=scheduled_start
        )

        assert 'typical_meeting_time' in suggestions
        assert 'average_duration_minutes' in suggestions
        assert 'recommendation' in suggestions

    @pytest.mark.asyncio
    async def test_analyze_smart_scheduling_with_no_history(self, service, mock_cosmos_containers):
        """Test smart scheduling with no historical meetings"""
        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[])

        scheduled_start = datetime(2026, 2, 3, 14, 0, tzinfo=timezone.utc)
        suggestions = await service._analyze_smart_scheduling(
            participants=['john@example.com'],
            scheduled_start=scheduled_start
        )

        assert suggestions is not None
        assert 'recommendation' in suggestions

    @pytest.mark.asyncio
    async def test_generate_briefing_pack_complete(self, service, mock_cosmos_containers):
        """Test complete briefing pack generation"""
        # Mock historical meetings
        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting1',
                'title': 'Previous Meeting',
                'participants': ['john@example.com', 'jane@example.com'],
                'scheduled_start': '2026-01-15T10:00:00Z',
                'status': 'completed',
                'analysis': {
                    'summary_json': {'summary': 'Discussed project updates'},
                    'action_items_json': {
                        'action_items': [
                            {'task': 'Task 1', 'assignee': 'John', 'status': 'open', 'due_date': '2026-02-10'}
                        ]
                    },
                    'decisions_json': {
                        'decisions': [
                            {'decision': 'Approve budget', 'status': 'pending', 'context': 'Q1'}
                        ]
                    }
                }
            }
        ])

        meeting_id = 'meeting123'
        user_id = 'john@example.com'
        participants = ['john@example.com', 'jane@example.com']
        scheduled_start = datetime(2026, 2, 3, 14, 0, tzinfo=timezone.utc)

        briefing_pack = await service.generate_briefing_pack(
            meeting_id=meeting_id,
            user_id=user_id,
            participants=participants,
            scheduled_start=scheduled_start
        )

        assert isinstance(briefing_pack, BriefingPackContent)
        assert len(briefing_pack.previous_meetings) > 0
        assert len(briefing_pack.open_action_items) > 0
        assert len(briefing_pack.pending_decisions) > 0
        assert len(briefing_pack.suggested_agenda) > 0
        assert briefing_pack.smart_scheduling_suggestions is not None

    @pytest.mark.asyncio
    async def test_generate_briefing_pack_with_no_history(self, service, mock_cosmos_containers):
        """Test briefing pack generation with no historical data"""
        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[])

        meeting_id = 'meeting123'
        user_id = 'john@example.com'
        participants = ['john@example.com']
        scheduled_start = datetime(2026, 2, 3, 14, 0, tzinfo=timezone.utc)

        briefing_pack = await service.generate_briefing_pack(
            meeting_id=meeting_id,
            user_id=user_id,
            participants=participants,
            scheduled_start=scheduled_start
        )

        assert isinstance(briefing_pack, BriefingPackContent)
        assert briefing_pack.previous_meetings == []
        assert briefing_pack.open_action_items == []
        assert briefing_pack.pending_decisions == []
        # Should still have suggested agenda (generic fallback)
        assert len(briefing_pack.suggested_agenda) > 0

    @pytest.mark.asyncio
    async def test_save_briefing_pack(self, service, mock_cosmos_containers):
        """Test saving briefing pack to Cosmos DB"""
        briefing_content = BriefingPackContent(
            previous_meetings=[],
            open_action_items=[],
            pending_decisions=[],
            suggested_agenda=['Item 1', 'Item 2'],
            smart_scheduling_suggestions={'recommendation': 'Good time'}
        )

        mock_cosmos_containers['prep'].upsert_item = Mock()

        await service.save_briefing_pack(
            meeting_id='meeting123',
            user_id='john@example.com',
            participants=['john@example.com', 'jane@example.com'],
            scheduled_start=datetime(2026, 2, 3, 14, 0, tzinfo=timezone.utc),
            briefing_content=briefing_content
        )

        mock_cosmos_containers['prep'].upsert_item.assert_called_once()
        call_args = mock_cosmos_containers['prep'].upsert_item.call_args[0][0]

        assert call_args['id'] == 'prep_meeting123'
        assert call_args['meeting_id'] == 'meeting123'
        assert call_args['user_id'] == 'john@example.com'
        assert 'briefing_pack' in call_args

    @pytest.mark.asyncio
    async def test_get_briefing_pack(self, service, mock_cosmos_containers):
        """Test retrieving briefing pack from Cosmos DB"""
        mock_cosmos_containers['prep'].read_item = Mock(return_value={
            'id': 'prep_meeting123',
            'meeting_id': 'meeting123',
            'user_id': 'john@example.com',
            'briefing_pack': {
                'previous_meetings': [],
                'open_action_items': [],
                'pending_decisions': [],
                'suggested_agenda': ['Item 1'],
                'smart_scheduling_suggestions': {'recommendation': 'test'}
            }
        })

        briefing_pack = await service.get_briefing_pack(meeting_id='meeting123')

        assert briefing_pack is not None
        assert briefing_pack['meeting_id'] == 'meeting123'
        mock_cosmos_containers['prep'].read_item.assert_called_once_with(
            item='prep_meeting123',
            partition_key='meeting123'
        )

    @pytest.mark.asyncio
    async def test_get_briefing_pack_not_found(self, service, mock_cosmos_containers):
        """Test retrieving non-existent briefing pack"""
        from azure.cosmos.exceptions import CosmosResourceNotFoundError

        mock_cosmos_containers['prep'].read_item = Mock(
            side_effect=CosmosResourceNotFoundError(message="Not found")
        )

        briefing_pack = await service.get_briefing_pack(meeting_id='nonexistent')

        assert briefing_pack is None

    @pytest.mark.asyncio
    async def test_participant_overlap_calculation(self, service, mock_cosmos_containers):
        """Test calculation of participant overlap between meetings"""
        mock_cosmos_containers['meetings'].query_items = Mock(return_value=[
            {
                'id': 'meeting1',
                'participants': ['john@example.com', 'jane@example.com', 'bob@example.com'],
                'scheduled_start': '2026-01-15T10:00:00Z',
                'status': 'completed'
            },
            {
                'id': 'meeting2',
                'participants': ['john@example.com', 'alice@example.com'],
                'scheduled_start': '2026-01-20T10:00:00Z',
                'status': 'completed'
            },
            {
                'id': 'meeting3',
                'participants': ['alice@example.com', 'bob@example.com'],
                'scheduled_start': '2026-01-25T10:00:00Z',
                'status': 'completed'
            }
        ])

        # Query with john and jane should prioritize meeting1 (2 matches)
        meetings = await service._find_similar_meetings(
            participants=['john@example.com', 'jane@example.com'],
            exclude_meeting_id='',
            limit=5
        )

        # meeting1 should be first (highest overlap)
        assert meetings[0]['id'] == 'meeting1'
