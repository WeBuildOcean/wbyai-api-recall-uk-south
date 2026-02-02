"""
Pytest configuration and shared fixtures
Mocks Azure services at import time to avoid dependency issues
"""
import sys
from unittest.mock import Mock, MagicMock

# Mock Azure modules before any imports
sys.modules['azure'] = MagicMock()
sys.modules['azure.communication'] = MagicMock()
sys.modules['azure.communication.email'] = MagicMock()
sys.modules['azure.cosmos'] = MagicMock()
sys.modules['azure.cosmos.exceptions'] = MagicMock()
sys.modules['azure.identity'] = MagicMock()
sys.modules['azure.keyvault'] = MagicMock()
sys.modules['azure.keyvault.secrets'] = MagicMock()
sys.modules['azure.functions'] = MagicMock()

# Mock OpenAI
sys.modules['openai'] = MagicMock()

# Create mock classes for Azure Communication Email
EmailClient = Mock()
EmailContent = Mock()
EmailAddress = Mock()
EmailMessage = Mock()
EmailRecipients = Mock()

sys.modules['azure.communication.email'].EmailClient = EmailClient
sys.modules['azure.communication.email'].EmailContent = EmailContent
sys.modules['azure.communication.email'].EmailAddress = EmailAddress
sys.modules['azure.communication.email'].EmailMessage = EmailMessage
sys.modules['azure.communication.email'].EmailRecipients = EmailRecipients

# Create mock exception classes
CosmosResourceNotFoundError = type('CosmosResourceNotFoundError', (Exception,), {})
sys.modules['azure.cosmos.exceptions'].CosmosResourceNotFoundError = CosmosResourceNotFoundError
