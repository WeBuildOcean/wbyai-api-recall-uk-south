# Test Suite for Meeting Prep Agent

Comprehensive test coverage for Meeting Preparation Agent and post-meeting email features.

## Test Coverage

### Unit Tests (`tests/unit/`)

1. **test_email_service.py** - EmailService class
   - ACS email client initialization
   - Briefing pack email sending
   - Post-meeting summary email sending
   - Error handling and fallbacks
   - HTML escaping and Unicode support

2. **test_email_helpers.py** - Email orchestration
   - Post-meeting email personalization
   - Action item filtering by participant
   - Email delivery tracking
   - User settings integration

3. **test_meeting_prep_service.py** - MeetingPrepService class
   - Historical meeting analysis
   - Action item aggregation
   - Decision tracking
   - AI agenda generation
   - Smart scheduling analysis
   - Briefing pack generation

### Integration Tests (`tests/integration/`)

1. **test_recall_send_briefing_packs.py** - Timer function
   - Scheduled briefing delivery (24-30 hour window)
   - User settings checks
   - Duplicate prevention
   - Error handling

2. **test_recall_get_briefing_pack.py** - HTTP GET endpoint
   - Briefing pack retrieval
   - Authorization checks
   - Error handling

3. **test_recall_suggest_agenda.py** - HTTP POST endpoint
   - AI agenda generation
   - Historical context analysis
   - Input validation

## Running Tests

### Install Test Dependencies

```bash
pip install -r tests/requirements.txt
```

### Run All Tests

```bash
pytest
```

### Run Specific Test Categories

```bash
# Unit tests only (fast)
pytest tests/unit/

# Integration tests only
pytest tests/integration/

# Run specific test file
pytest tests/unit/test_email_service.py

# Run specific test function
pytest tests/unit/test_email_service.py::TestEmailService::test_send_briefing_pack_success
```

### Run with Coverage Report

```bash
# Generate HTML coverage report
pytest --cov --cov-report=html

# View coverage report
# Open htmlcov/index.html in browser
```

### Run Tests in Parallel

```bash
# Install pytest-xdist
pip install pytest-xdist

# Run tests in parallel (4 workers)
pytest -n 4
```

## Test Configuration

### pytest.ini

- Minimum coverage: 80%
- Test timeout: 30 seconds per test
- Auto-discovery of async tests
- HTML and terminal coverage reports

### Markers

Tests are categorized with markers:

- `@pytest.mark.unit` - Fast, isolated unit tests
- `@pytest.mark.integration` - Integration tests with Azure Functions
- `@pytest.mark.asyncio` - Async tests (auto-detected)
- `@pytest.mark.slow` - Tests requiring external services

## Mocking Strategy

### Azure Services

All Azure services are mocked in tests:

- **Azure Communication Services**: Mocked EmailClient
- **Cosmos DB**: Mocked container operations
- **Key Vault**: Mocked secret retrieval
- **OpenAI**: Mocked chat completions

### Example Mocking Pattern

```python
@pytest.fixture
def mock_email_client(self):
    with patch('shared.email_service.EmailClient') as mock:
        mock_instance = Mock()
        mock_instance.begin_send = AsyncMock()
        mock.from_connection_string.return_value = mock_instance
        yield mock
```

## Coverage Goals

| Component | Target Coverage | Status |
|-----------|----------------|--------|
| shared/email_service.py | 80%+ | ✅ |
| shared/email_helpers.py | 80%+ | ✅ |
| shared/meeting_prep_service.py | 80%+ | ✅ |
| recall_send_briefing_packs/ | 80%+ | ✅ |
| recall_get_briefing_pack/ | 80%+ | ✅ |
| recall_suggest_agenda/ | 80%+ | ✅ |

## CI/CD Integration

### GitHub Actions

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install -r tests/requirements.txt
      - name: Run tests
        run: pytest
```

## Test Data

### Sample Test Data

Tests use realistic sample data:

- Meeting records with participants
- Action items with assignees and due dates
- Historical meeting summaries
- User settings with preferences

### Test Isolation

Each test is isolated:

- No shared state between tests
- Mocks reset between tests
- Clean test data for each test

## Troubleshooting

### Common Issues

1. **Import Errors**
   - Ensure PYTHONPATH includes project root
   - Check sys.path modifications in test files

2. **Async Test Failures**
   - Verify pytest-asyncio is installed
   - Check asyncio_mode in pytest.ini

3. **Coverage Not Reaching 80%**
   - Review htmlcov/index.html for uncovered lines
   - Add tests for edge cases and error paths

4. **Slow Tests**
   - Check for missing async mocks (use AsyncMock)
   - Verify external service calls are mocked

## Best Practices

1. **Test Naming**: Use descriptive test names
   - `test_send_briefing_pack_success` ✅
   - `test_email` ❌

2. **Arrange-Act-Assert**: Follow AAA pattern
   ```python
   def test_example(self):
       # Arrange
       service = EmailService()

       # Act
       result = await service.send_email(...)

       # Assert
       assert result is True
   ```

3. **One Assertion Per Test**: Focus on single behavior
   - Exception: Related assertions (e.g., status code + response body)

4. **Mock External Dependencies**: Never call real services
   - Azure Communication Services
   - Cosmos DB
   - OpenAI API

5. **Test Error Paths**: Don't just test happy paths
   - Network failures
   - Invalid input
   - Missing data

## Contributing

When adding new features:

1. Write tests FIRST (TDD approach)
2. Ensure 80%+ coverage
3. Run full test suite before committing
4. Update this README if adding new test categories

## Support

For test issues:
- Check logs: `pytest --log-cli-level=DEBUG`
- Review coverage: Open htmlcov/index.html
- Run specific test: `pytest -k test_name -v`
