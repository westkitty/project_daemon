#!/bin/bash

# Configuration
SERVER="BigMac.local"   # Or IP address
USER="Andrew"
REMOTE_PATH="/Users/andrew/Desktop/Anti_grav/project_daemon"

echo "🚀 Deploying DAEMON to Big Mac..."

# Sync server code and configuration
rsync -avz --exclude '.venv' --exclude '__pycache__' --exclude 'data/' \
    server/ $USER@$SERVER:$REMOTE_PATH/server/

# Sync scripts
rsync -avz scripts/ $USER@$SERVER:$REMOTE_PATH/scripts/

# Ensure data directory exists on remote
ssh $USER@$SERVER "mkdir -p $REMOTE_PATH/data/chroma $REMOTE_PATH/logs"

echo "✅ Deployment complete."
echo "Note: Ensure Ollama is running on Big Mac and pull the required model."
