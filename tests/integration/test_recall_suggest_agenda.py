"""
Integration tests for recall_suggest_agenda HTTP endpoint
Tests AI-powered agenda generation API
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
import json
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))


class TestRecallSuggestAgenda:
    """Integration tests for POST agenda suggestion endpoint"""

    @pytest.fixture
    def mock_http_request(self):
        """Mock Azure Functions HttpRequest"""
        def create_request(body):
            req = Mock()
            req.get_json = Mock(return_value=body)
            return req
        return create_request

    @pytest.fixture
    def mock_meeting_prep_service(self):
        """Mock MeetingPrepService"""
        with patch('recall_suggest_agenda.MeetingPrepService') as mock:
            instance = Mock()
            instance._find_similar_meetings = AsyncMock(return_value=[
                {
                    'id': 'meeting1',
                    'title': 'Q4 Review',
                    'analysis': {
                        'summary_json': {'summary': 'Discussed Q4 performance'}
                    }
                }
            ])
            instance._aggregate_open_action_items = AsyncMock(return_value=[
                {'task': 'Review budget', 'assignee': 'John'}
            ])
            instance._extract_pending_decisions = AsyncMock(return_value=[
                {'decision': 'Approve Q1 plan', 'context': 'Strategic planning'}
            ])
            instance._generate_suggested_agenda = AsyncMock(return_value=[
                'Review previous action items',
                'Discuss Q1 planning',
                'Budget approval',
                'Team updates'
            ])
            mock.return_value = instance
            yield instance

    @pytest.mark.asyncio
    async def test_suggest_agenda_success(self, mock_http_request, mock_meeting_prep_service):
        """Test successful agenda suggestion generation"""
        body = {
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com', 'user2@example.com'],
            'meeting_context': {
                'title': 'Q1 Planning Meeting',
                'description': 'Discuss Q1 goals and budget'
            }
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())

        assert 'suggested_agenda' in data
        assert isinstance(data['suggested_agenda'], list)
        assert len(data['suggested_agenda']) > 0
        assert 'context' in data
        assert 'previous_meetings_count' in data['context']

    @pytest.mark.asyncio
    async def test_suggest_agenda_with_minimal_input(self, mock_http_request, mock_meeting_prep_service):
        """Test agenda suggestion with minimal required fields"""
        body = {
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com']
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())
        assert 'suggested_agenda' in data

    @pytest.mark.asyncio
    async def test_missing_user_id(self, mock_http_request, mock_meeting_prep_service):
        """Test missing user_id returns 400"""
        body = {
            'participants': ['user1@example.com']
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 400
        data = json.loads(response.get_body())
        assert 'error' in data

    @pytest.mark.asyncio
    async def test_missing_participants(self, mock_http_request, mock_meeting_prep_service):
        """Test missing participants returns 400"""
        body = {
            'user_id': 'user1@example.com'
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 400
        data = json.loads(response.get_body())
        assert 'error' in data

    @pytest.mark.asyncio
    async def test_empty_participants_list(self, mock_http_request, mock_meeting_prep_service):
        """Test empty participants list returns 400"""
        body = {
            'user_id': 'user1@example.com',
            'participants': []
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 400
        data = json.loads(response.get_body())
        assert 'error' in data

    @pytest.mark.asyncio
    async def test_invalid_json_body(self, mock_http_request, mock_meeting_prep_service):
        """Test invalid JSON body returns 400"""
        req = Mock()
        req.get_json = Mock(side_effect=ValueError("Invalid JSON"))

        from recall_suggest_agenda import main

        response = await main(req)

        assert response.status_code == 400
        data = json.loads(response.get_body())
        assert 'error' in data

    @pytest.mark.asyncio
    async def test_with_meeting_context(self, mock_http_request, mock_meeting_prep_service):
        """Test agenda suggestion uses meeting context"""
        body = {
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com', 'user2@example.com'],
            'meeting_context': {
                'title': 'Strategic Planning',
                'description': 'Long-term strategy discussion',
                'duration_minutes': 60
            }
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())

        # Verify meeting context is used
        mock_meeting_prep_service._generate_suggested_agenda.assert_called_once()

    @pytest.mark.asyncio
    async def test_response_includes_context_metadata(self, mock_http_request, mock_meeting_prep_service):
        """Test response includes helpful context metadata"""
        body = {
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com', 'user2@example.com']
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())

        context = data['context']
        assert 'previous_meetings_count' in context
        assert 'open_action_items_count' in context
        assert 'pending_decisions_count' in context

    @pytest.mark.asyncio
    async def test_no_historical_data_available(self, mock_http_request, mock_meeting_prep_service):
        """Test agenda suggestion when no historical data exists"""
        mock_meeting_prep_service._find_similar_meetings = AsyncMock(return_value=[])
        mock_meeting_prep_service._aggregate_open_action_items = AsyncMock(return_value=[])
        mock_meeting_prep_service._extract_pending_decisions = AsyncMock(return_value=[])
        mock_meeting_prep_service._generate_suggested_agenda = AsyncMock(return_value=[
            'Meeting introduction',
            'Discussion topics',
            'Next steps'
        ])

        body = {
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com']
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())

        assert len(data['suggested_agenda']) > 0
        assert data['context']['previous_meetings_count'] == 0

    @pytest.mark.asyncio
    async def test_handles_service_errors_gracefully(self, mock_http_request, mock_meeting_prep_service):
        """Test handles service errors and returns 500"""
        mock_meeting_prep_service._find_similar_meetings = AsyncMock(
            side_effect=Exception("Database connection error")
        )

        body = {
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com']
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 500
        data = json.loads(response.get_body())
        assert 'error' in data

    @pytest.mark.asyncio
    async def test_multiple_participants(self, mock_http_request, mock_meeting_prep_service):
        """Test agenda suggestion with multiple participants"""
        body = {
            'user_id': 'user1@example.com',
            'participants': [
                'user1@example.com',
                'user2@example.com',
                'user3@example.com',
                'user4@example.com'
            ]
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())
        assert 'suggested_agenda' in data

        # Verify participants were passed to service
        call_args = mock_meeting_prep_service._find_similar_meetings.call_args
        assert len(call_args[1]['participants']) == 4

    @pytest.mark.asyncio
    async def test_agenda_items_are_strings(self, mock_http_request, mock_meeting_prep_service):
        """Test all agenda items are returned as strings"""
        body = {
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com']
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())

        for item in data['suggested_agenda']:
            assert isinstance(item, str)
            assert len(item) > 0

    @pytest.mark.asyncio
    async def test_large_number_of_participants(self, mock_http_request, mock_meeting_prep_service):
        """Test handles large number of participants"""
        body = {
            'user_id': 'user1@example.com',
            'participants': [f'user{i}@example.com' for i in range(1, 51)]  # 50 participants
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())
        assert 'suggested_agenda' in data

    @pytest.mark.asyncio
    async def test_special_characters_in_meeting_context(self, mock_http_request, mock_meeting_prep_service):
        """Test handles special characters in meeting context"""
        body = {
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com'],
            'meeting_context': {
                'title': 'Q&A Session: "Future" Plans & <Strategy>',
                'description': 'Discussion about café ☕ and résumé reviews'
            }
        }

        from recall_suggest_agenda import main

        req = mock_http_request(body)
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())
        assert 'suggested_agenda' in data
