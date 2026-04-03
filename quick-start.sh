#!/bin/bash

# AEGISVAULT OMEGA-ONE - Quick Start Script
# This script sets up and runs the trading bot

set -e

echo "========================================="
echo "AEGISVAULT OMEGA-ONE Trading Bot"
echo "Quick Start Setup"
echo "========================================="
echo ""

# Check if running on Linux
if [[ "$OSTYPE" != "linux-gnu"* ]]; then
    echo "⚠️  Warning: This system requires Linux for CPU pinning"
    echo "   Development mode will work but without core pinning"
    echo ""
fi

# Check Python version
echo "Checking Python version..."
if command -v python3.13 &> /dev/null; then
    PYTHON_VERSION=$(python3.13 --version)
    echo "✅ Found: $PYTHON_VERSION"
else
    echo "❌ Python 3.13t not found"
    echo "   Please install Python 3.13 free-threaded build"
    echo "   Visit: https://www.python.org/downloads/"
    exit 1
fi

# Check Docker
echo "Checking Docker..."
if command -v docker &> /dev/null; then
    echo "✅ Docker installed"
else
    echo "❌ Docker not found"
    echo "   Please install Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

# Check Docker Compose
echo "Checking Docker Compose..."
if command -v docker-compose &> /dev/null; then
    echo "✅ Docker Compose installed"
else
    echo "❌ Docker Compose not found"
    echo "   Please install Docker Compose"
    exit 1
fi

# Create logs directory
echo ""
echo "Creating logs directory..."
mkdir -p logs
echo "✅ Logs directory created"

# Check for environment variables
echo ""
echo "Checking environment variables..."
if [ -z "$DHAN_API_KEY" ]; then
    echo "⚠️  DHAN_API_KEY not set"
    echo "   Set it with: export DHAN_API_KEY='your_key'"
fi
if [ -z "$DHAN_ACCESS_TOKEN" ]; then
    echo "⚠️  DHAN_ACCESS_TOKEN not set"
fi
if [ -z "$DHAN_CLIENT_ID" ]; then
    echo "⚠️  DHAN_CLIENT_ID not set"
fi

# Increase shared memory limits
echo ""
echo "Configuring shared memory..."
if [ -w /proc/sys/kernel/shmmax ]; then
    echo 268435456 | sudo tee /proc/sys/kernel/shmmax > /dev/null
    echo "✅ Shared memory limit increased to 256MB"
else
    echo "⚠️  Cannot increase shared memory limit (requires root)"
fi

# Build Docker images
echo ""
echo "Building Docker images..."
cd deployment
docker-compose build
echo "✅ Docker images built"

# Start services
echo ""
echo "Starting services..."
docker-compose up -d
echo "✅ Services started"

# Wait for services to be ready
echo ""
echo "Waiting for services to initialize..."
sleep 5

# Check service status
echo ""
echo "Service Status:"
docker-compose ps

# Show logs
echo ""
echo "========================================="
echo "Setup Complete!"
echo "========================================="
echo ""
echo "📊 Dashboard: http://localhost:3000"
echo "🔌 WebSocket: ws://localhost:8765"
echo ""
echo "To view logs:"
echo "  docker-compose logs -f trading-engine"
echo "  docker-compose logs -f monitoring-service"
echo "  docker-compose logs -f dashboard"
echo ""
echo "To stop services:"
echo "  docker-compose down"
echo ""
echo "Emergency Kill Switch:"
echo "  Click red button in dashboard or run:"
echo "  python -c 'from engine.shared_memory.ipc import KillSwitch; k=KillSwitch(); k.set_active(True)'"
echo ""
echo "========================================="
