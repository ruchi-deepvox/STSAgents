#!/bin/bash
# Deployment script for LiveKit Voice Agent on Ubuntu

set -e

echo "🚀 LiveKit Voice Agent - EC2 Deployment Script"
echo "================================================"

# Update system
echo "📦 Updating system packages..."
sudo apt update && sudo apt upgrade -y

# Install Python 3.12 if not present
echo "🐍 Installing Python 3.12..."
sudo apt install -y software-properties-common
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.12 python3.12-venv python3.12-dev

# Install uv package manager
echo "📦 Installing uv package manager..."
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env

# Install LiveKit CLI
echo "🔧 Installing LiveKit CLI..."
curl -sSL https://get.livekit.io/cli | bash

# Create app directory
APP_DIR="$HOME/livekit-agent"
echo "📁 Setting up application directory: $APP_DIR"

if [ -d "$APP_DIR" ]; then
    echo "Directory exists, pulling latest changes..."
    cd $APP_DIR
    git pull
else
    echo "Cloning repository..."
    # Replace with your actual GitHub repo URL
    git clone https://github.com/YOUR_USERNAME/STSAgents.git $APP_DIR
    cd $APP_DIR
fi

# Install dependencies
echo "📦 Installing Python dependencies..."
uv sync

# Download model files
echo "📥 Downloading model files..."
uv run agent.py download-files || true

echo ""
echo "✅ Deployment complete!"
echo ""
echo "📝 Next steps:"
echo "   1. Create .env.local file with your credentials:"
echo "      nano $APP_DIR/.env.local"
echo ""
echo "   2. Add these variables:"
echo "      LIVEKIT_API_KEY=your_key"
echo "      LIVEKIT_API_SECRET=your_secret"
echo "      LIVEKIT_URL=wss://your-project.livekit.cloud"
echo "      OPENAI_API_KEY=your_openai_key"
echo "      SIP_TRUNK_ID=ST_your_trunk_id"
echo ""
echo "   3. Start the services:"
echo "      ./start.sh"
echo ""

