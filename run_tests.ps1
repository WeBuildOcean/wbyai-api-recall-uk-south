# Test runner script for Meeting Prep Agent (PowerShell)

param(
    [Parameter(Mandatory=$false)]
    [string]$TestPath = "",

    [Parameter(Mandatory=$false)]
    [switch]$Coverage = $false
)

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "Meeting Prep Agent - Test Suite" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host ""

# Check if pytest is installed
try {
    $null = pytest --version 2>&1
} catch {
    Write-Host "❌ pytest not found. Installing test dependencies..." -ForegroundColor Yellow
    pip install -r tests/requirements.txt
}

# Run tests based on parameters
if ($TestPath -eq "unit") {
    Write-Host "Running unit tests only..." -ForegroundColor Yellow
    pytest tests/unit/ -v
}
elseif ($TestPath -eq "integration") {
    Write-Host "Running integration tests only..." -ForegroundColor Yellow
    pytest tests/integration/ -v
}
elseif ($Coverage) {
    Write-Host "Running tests with coverage report..." -ForegroundColor Yellow
    pytest --cov --cov-report=html --cov-report=term
    Write-Host ""
    Write-Host "✅ Coverage report generated: htmlcov/index.html" -ForegroundColor Green
}
elseif ($TestPath -ne "") {
    Write-Host "Running specific test: $TestPath" -ForegroundColor Yellow
    pytest $TestPath -v
}
else {
    Write-Host "Running all tests..." -ForegroundColor Yellow
    pytest -v
}

Write-Host ""
Write-Host "=========================================" -ForegroundColor Green
Write-Host "✅ Tests completed successfully!" -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Green
