#!/bin/bash
# Start LiveKit Agent and API services

APP_DIR="$HOME/livekit-agent"
cd $APP_DIR

# Check if .env.local exists
if [ ! -f ".env.local" ]; then
    echo "❌ Error: .env.local file not found!"
    echo "Please create it with your credentials first."
    exit 1
fi

echo "🚀 Starting LiveKit Voice Agent Services..."

# Kill any existing processes
pkill -f "agent.py" 2>/dev/null || true
pkill -f "api.py" 2>/dev/null || true

# Start agent in background
echo "🤖 Starting Agent..."
nohup uv run agent.py dev > logs/agent.log 2>&1 &
AGENT_PID=$!
echo "   Agent PID: $AGENT_PID"

# Wait a moment for agent to start
sleep 2

# Start API in background
echo "🌐 Starting API server..."
nohup uv run api.py > logs/api.log 2>&1 &
API_PID=$!
echo "   API PID: $API_PID"

# Save PIDs for later
echo $AGENT_PID > .agent.pid
echo $API_PID > .api.pid

echo ""
echo "✅ Services started!"
echo ""
echo "📊 View logs:"
echo "   Agent: tail -f logs/agent.log"
echo "   API:   tail -f logs/api.log"
echo ""
echo "🌐 API available at: http://$(curl -s ifconfig.me):8000"
echo "📖 API docs at: http://$(curl -s ifconfig.me):8000/docs"
echo ""
echo "🛑 To stop services: ./stop.sh"

