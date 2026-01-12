"""
Configuration for Financial Bill Tracker Discord Bot
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Discord Configuration
DISCORD_BOT_TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "")  # Your bot token
DISCORD_CHANNEL_ID = os.environ.get("DISCORD_CHANNEL_ID", "")  # Channel where bank messages arrive
DISCORD_REPORT_CHANNEL_ID = os.environ.get("DISCORD_REPORT_CHANNEL_ID", "")  # Channel to post daily reports

# OpenAI Configuration
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")  # Your OpenAI API key
OPENAI_MODEL = "gpt-5-mini"  # Cost-effective model, can use "gpt-4o" for better quality

# AWS S3 Backup Configuration
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY", "")
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME", "")

# Path to payment history database
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
PAYMENTS_DB_PATH = os.path.join(DATA_DIR, "payments.db")

# Bill Categories - used as hints for the AI
# Customize this list with your own bill categories and identifiers
# Adding specific identifiers (e.g., "Rent (LANDLORD-123)") helps the AI match transactions
BILL_CATEGORIES = [
    "Rent",
    "Apple Card",
    "Chase Credit Card",
    "Amex Credit Card",
    "Discover Credit Card",
    "Internet",
    "Phone",
    "Other Credit Card",
]
