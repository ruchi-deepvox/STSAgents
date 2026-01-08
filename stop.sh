#!/bin/bash
# Stop LiveKit Agent and API services

echo "🛑 Stopping LiveKit Voice Agent Services..."

# Kill processes
pkill -f "agent.py" 2>/dev/null && echo "   Agent stopped" || echo "   Agent was not running"
pkill -f "api.py" 2>/dev/null && echo "   API stopped" || echo "   API was not running"

# Clean up PID files
rm -f .agent.pid .api.pid 2>/dev/null

echo "✅ All services stopped"

