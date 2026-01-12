#!/bin/bash

# Check if Railway CLI is installed
if ! command -v railway &> /dev/null; then
    echo "❌ Railway CLI not found."
    echo "Please install it using: npm i -g @railway/cli"
    exit 1
fi

# Check if logged in
railway whoami &> /dev/null
if [ $? -ne 0 ]; then
    echo "⚠️  You need to login to Railway first."
    railway login
fi

echo "🚀 Deploying to Railway..."
railway up
