"""
Integration tests for recall_get_briefing_pack HTTP endpoint
Tests briefing pack retrieval API
"""
import pytest
from unittest.mock import Mock, patch
import json
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))


class TestRecallGetBriefingPack:
    """Integration tests for GET briefing pack endpoint"""

    @pytest.fixture
    def mock_http_request(self):
        """Mock Azure Functions HttpRequest"""
        def create_request(meeting_id='meeting123', user_id='user1@example.com'):
            req = Mock()
            req.route_params = {'meeting_id': meeting_id}
            req.params = Mock()
            req.params.get = Mock(return_value=user_id)
            return req
        return create_request

    @pytest.fixture
    def mock_cosmos_container(self):
        """Mock Cosmos DB container"""
        with patch('recall_get_briefing_pack.get_cosmos_container') as mock:
            container = Mock()
            mock.return_value = container
            yield container

    @pytest.mark.asyncio
    async def test_get_briefing_pack_success(self, mock_http_request, mock_cosmos_container):
        """Test successful briefing pack retrieval"""
        mock_cosmos_container.read_item = Mock(return_value={
            'id': 'prep_meeting123',
            'meeting_id': 'meeting123',
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com', 'user2@example.com'],
            'scheduled_start': '2026-02-03T14:00:00Z',
            'briefing_pack': {
                'previous_meetings': [
                    {'id': 'meeting1', 'title': 'Q4 Review'}
                ],
                'open_action_items': [
                    {'task': 'Review budget', 'assignee': 'User One'}
                ],
                'pending_decisions': [
                    {'decision': 'Approve Q1 plan'}
                ],
                'suggested_agenda': ['Budget discussion', 'Team updates'],
                'smart_scheduling_suggestions': {
                    'recommendation': 'Good meeting time'
                }
            },
            'created_at': '2026-02-02T14:00:00Z',
            'updated_at': '2026-02-02T14:00:00Z'
        })

        from recall_get_briefing_pack import main

        req = mock_http_request(meeting_id='meeting123', user_id='user1@example.com')
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())
        assert data['meeting_id'] == 'meeting123'
        assert 'briefing_pack' in data
        assert len(data['briefing_pack']['suggested_agenda']) == 2

    @pytest.mark.asyncio
    async def test_get_briefing_pack_not_found(self, mock_http_request, mock_cosmos_container):
        """Test retrieval when briefing pack doesn't exist"""
        from azure.cosmos.exceptions import CosmosResourceNotFoundError

        mock_cosmos_container.read_item = Mock(
            side_effect=CosmosResourceNotFoundError(message="Not found")
        )

        from recall_get_briefing_pack import main

        req = mock_http_request(meeting_id='nonexistent', user_id='user1@example.com')
        response = await main(req)

        assert response.status_code == 404
        data = json.loads(response.get_body())
        assert 'error' in data
        assert 'not found' in data['error'].lower()

    @pytest.mark.asyncio
    async def test_unauthorized_user_cannot_access(self, mock_http_request, mock_cosmos_container):
        """Test user without access gets 403 Forbidden"""
        mock_cosmos_container.read_item = Mock(return_value={
            'id': 'prep_meeting123',
            'meeting_id': 'meeting123',
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com', 'user2@example.com'],
            'briefing_pack': {}
        })

        from recall_get_briefing_pack import main

        # User3 is not the owner or participant
        req = mock_http_request(meeting_id='meeting123', user_id='user3@example.com')
        response = await main(req)

        assert response.status_code == 403
        data = json.loads(response.get_body())
        assert 'error' in data
        assert 'unauthorized' in data['error'].lower()

    @pytest.mark.asyncio
    async def test_participant_can_access_briefing(self, mock_http_request, mock_cosmos_container):
        """Test participant (not owner) can access briefing pack"""
        mock_cosmos_container.read_item = Mock(return_value={
            'id': 'prep_meeting123',
            'meeting_id': 'meeting123',
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com', 'user2@example.com'],
            'briefing_pack': {
                'suggested_agenda': ['Item 1']
            }
        })

        from recall_get_briefing_pack import main

        # User2 is a participant
        req = mock_http_request(meeting_id='meeting123', user_id='user2@example.com')
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())
        assert data['meeting_id'] == 'meeting123'

    @pytest.mark.asyncio
    async def test_missing_user_id_parameter(self, mock_http_request, mock_cosmos_container):
        """Test missing user_id parameter returns 400"""
        from recall_get_briefing_pack import main

        req = Mock()
        req.route_params = {'meeting_id': 'meeting123'}
        req.params = Mock()
        req.params.get = Mock(return_value=None)

        response = await main(req)

        assert response.status_code == 400
        data = json.loads(response.get_body())
        assert 'error' in data

    @pytest.mark.asyncio
    async def test_missing_meeting_id_parameter(self, mock_http_request, mock_cosmos_container):
        """Test missing meeting_id parameter returns 400"""
        from recall_get_briefing_pack import main

        req = Mock()
        req.route_params = {}
        req.params = Mock()
        req.params.get = Mock(return_value='user1@example.com')

        response = await main(req)

        assert response.status_code == 400
        data = json.loads(response.get_body())
        assert 'error' in data

    @pytest.mark.asyncio
    async def test_internal_server_error_handling(self, mock_http_request, mock_cosmos_container):
        """Test handles unexpected errors gracefully"""
        mock_cosmos_container.read_item = Mock(
            side_effect=Exception("Cosmos DB connection error")
        )

        from recall_get_briefing_pack import main

        req = mock_http_request()
        response = await main(req)

        assert response.status_code == 500
        data = json.loads(response.get_body())
        assert 'error' in data

    @pytest.mark.asyncio
    async def test_response_includes_all_fields(self, mock_http_request, mock_cosmos_container):
        """Test response includes all expected fields"""
        mock_cosmos_container.read_item = Mock(return_value={
            'id': 'prep_meeting123',
            'meeting_id': 'meeting123',
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com'],
            'scheduled_start': '2026-02-03T14:00:00Z',
            'briefing_pack': {
                'previous_meetings': [],
                'open_action_items': [],
                'pending_decisions': [],
                'suggested_agenda': [],
                'smart_scheduling_suggestions': None
            },
            'created_at': '2026-02-02T14:00:00Z',
            'updated_at': '2026-02-02T14:00:00Z'
        })

        from recall_get_briefing_pack import main

        req = mock_http_request()
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())

        assert 'meeting_id' in data
        assert 'user_id' in data
        assert 'participants' in data
        assert 'scheduled_start' in data
        assert 'briefing_pack' in data
        assert 'created_at' in data
        assert 'updated_at' in data

    @pytest.mark.asyncio
    async def test_empty_briefing_pack_returned_correctly(self, mock_http_request, mock_cosmos_container):
        """Test empty briefing pack is returned correctly"""
        mock_cosmos_container.read_item = Mock(return_value={
            'id': 'prep_meeting123',
            'meeting_id': 'meeting123',
            'user_id': 'user1@example.com',
            'participants': ['user1@example.com'],
            'briefing_pack': {
                'previous_meetings': [],
                'open_action_items': [],
                'pending_decisions': [],
                'suggested_agenda': [],
                'smart_scheduling_suggestions': None
            }
        })

        from recall_get_briefing_pack import main

        req = mock_http_request()
        response = await main(req)

        assert response.status_code == 200
        data = json.loads(response.get_body())
        briefing = data['briefing_pack']

        assert briefing['previous_meetings'] == []
        assert briefing['open_action_items'] == []
        assert briefing['pending_decisions'] == []
