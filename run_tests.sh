#!/bin/bash
# Test runner script for Meeting Prep Agent

set -e

echo "========================================="
echo "Meeting Prep Agent - Test Suite"
echo "========================================="
echo ""

# Check if pytest is installed
if ! command -v pytest &> /dev/null; then
    echo "❌ pytest not found. Installing test dependencies..."
    pip install -r tests/requirements.txt
fi

# Parse command line arguments
TEST_PATH="${1:-}"
COVERAGE_ONLY="${2:-}"

if [ "$TEST_PATH" = "unit" ]; then
    echo "Running unit tests only..."
    pytest tests/unit/ -v
elif [ "$TEST_PATH" = "integration" ]; then
    echo "Running integration tests only..."
    pytest tests/integration/ -v
elif [ "$TEST_PATH" = "coverage" ]; then
    echo "Running tests with coverage report..."
    pytest --cov --cov-report=html --cov-report=term
    echo ""
    echo "✅ Coverage report generated: htmlcov/index.html"
elif [ -n "$TEST_PATH" ]; then
    echo "Running specific test: $TEST_PATH"
    pytest "$TEST_PATH" -v
else
    echo "Running all tests..."
    pytest -v
fi

echo ""
echo "========================================="
echo "✅ Tests completed successfully!"
echo "========================================="
