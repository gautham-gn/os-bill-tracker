"""
Financial Bill Tracker Discord Bot with AI Analysis

Reads bank transaction messages from Discord, uses OpenAI to analyze payments,
and posts AI-generated summary reports.
"""

import os
import json
import urllib.request
import urllib.error
import boto3
from botocore.exceptions import ClientError
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import List, Optional
import sqlite3

from openai import OpenAI

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    DISCORD_BOT_TOKEN, 
    DISCORD_CHANNEL_ID, 
    DISCORD_REPORT_CHANNEL_ID,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    BILL_CATEGORIES,
    PAYMENTS_DB_PATH,
    DATA_DIR,
    AWS_ACCESS_KEY_ID,
    AWS_SECRET_ACCESS_KEY,
    AWS_REGION,
    S3_BUCKET_NAME
)


@dataclass
class Payment:
    """Detected payment from AI analysis."""
    message_id: str
    date: datetime
    category: str
    amount: Optional[float]
    description: str
    raw_message: str
    payment_date: Optional[str] = None


class BillTrackerBot:
    """Discord bot with AI-powered bill detection and reporting."""
    
    DISCORD_API = "https://discord.com/api/v10"
    
    def __init__(self):
        # Validate config
        if not DISCORD_BOT_TOKEN:
            raise ValueError("DISCORD_BOT_TOKEN not set in config.py")
        if not DISCORD_CHANNEL_ID:
            raise ValueError("DISCORD_CHANNEL_ID not set in config.py")
        if not OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not set in config.py")
        
        self.discord_token = DISCORD_BOT_TOKEN
        self.input_channel = DISCORD_CHANNEL_ID
        self.report_channel = DISCORD_REPORT_CHANNEL_ID or DISCORD_CHANNEL_ID # Channel where bank messages arrive
        self.openai = OpenAI(api_key=OPENAI_API_KEY)
        
        self._init_database()
    
    def _init_database(self):
        """Initialize SQLite database."""
        os.makedirs(DATA_DIR, exist_ok=True)
        conn = sqlite3.connect(PAYMENTS_DB_PATH)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id TEXT UNIQUE,
                date TEXT NOT NULL,
                category TEXT NOT NULL,
                amount REAL,
                description TEXT,
                raw_message TEXT
            )
        """)
        
        # Migration: Add payment_date column if it doesn't exist
        try:
            conn.execute("ALTER TABLE payments ADD COLUMN payment_date TEXT")
            print("(OK) Migrated database: Added payment_date column")
        except sqlite3.OperationalError:
            pass  # Column likely already exists
            
        conn.commit()
        conn.close()
    
    # ─────────────────────────────────────────────────────────────
    # Discord API
    # ─────────────────────────────────────────────────────────────
    
    def _discord_request(self, method: str, endpoint: str, data: dict = None) -> dict:
        """Make Discord API request."""
        url = f"{self.DISCORD_API}{endpoint}"
        headers = {
            "Authorization": f"Bot {self.discord_token}",
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://github.com/your-username/os-bill-tracker, 1.0)"
        }
        
        body = json.dumps(data).encode() if data else None
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        
        try:
            with urllib.request.urlopen(request) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as e:
            error_body = e.read().decode()
            
            # Provide helpful error messages
            if e.code == 401:
                raise RuntimeError(
                    f"(MISSING) Discord 401 Unauthorized: Invalid bot token.\n"
                    f"   Check DISCORD_BOT_TOKEN in .env"
                )
            elif e.code == 403:
                raise RuntimeError(
                    f"(MISSING) Discord 403 Forbidden: Bot lacks permissions.\n"
                    f"   Fixes:\n"
                    f"   1. Enable 'Message Content Intent' in Discord Developer Portal > Bot\n"
                    f"   2. Re-invite bot with Read Messages + Read Message History permissions\n"
                    f"   3. Make sure bot can access channel {self.input_channel}\n"
                    f"   Error: {error_body}"
                )
            elif e.code == 404:
                raise RuntimeError(
                    f"(MISSING) Discord 404 Not Found: Invalid channel ID.\n"
                    f"   Channel ID: {self.input_channel}\n"
                    f"   Make sure DISCORD_CHANNEL_ID in .env is correct"
                )
            else:
                raise RuntimeError(f"Discord API error ({e.code}): {error_body}")
    
    def get_discord_messages(self, days_back: int = 30) -> List[dict]:
        """Fetch messages from Discord channel."""
        messages = self._discord_request("GET", f"/channels/{self.input_channel}/messages?limit=100")
        
        threshold = datetime.now() - timedelta(days=days_back)
        result = []
        
        for msg in messages:
            date = datetime.fromisoformat(msg["timestamp"].replace("+00:00", "").replace("Z", ""))
            if date >= threshold and msg["content"].strip():
                result.append({
                    "id": msg["id"],
                    "date": date.isoformat(),
                    "content": msg["content"]
                })
        
        return result
    
    def post_to_discord(self, content: str):
        """Post message to report channel."""
        self._discord_request("POST", f"/channels/{self.report_channel}/messages", {"content": content})
    
    # ─────────────────────────────────────────────────────────────
    # OpenAI Analysis
    # ─────────────────────────────────────────────────────────────
    
    def analyze_messages_with_ai(self, messages: List[dict]) -> List[Payment]:
        """Use OpenAI to analyze messages and detect bill payments."""
        if not messages:
            return []
        
        # Build prompt
        messages_text = "\n".join([
            f"Message {i}: [{m['date']}] {m['content']}" for i, m in enumerate(messages)
        ])
        
        categories_hint = "\n".join([f"- {c}" for c in BILL_CATEGORIES])
        
        prompt = f'''Analyze these financial transaction messages and identify bill payments.

Known bill categories:
{categories_hint}

Messages:
{messages_text}

For each bill payment found, extract:
1. category - The bill type (use names from the list above or create new ones if needed)
2. amount - The dollar amount (number only, no $)
3. description - Brief description of the transaction
4. message_index - The message number specified above (e.g. 0 for "Message 0")
5. payment_date - The date the payment was made/processed as found in the text (e.g. "12/18/25", "12/15/2025"). Format as MM/DD/YYYY if possible. If not found in text, leave null.

Look for these patterns:
- "AutoPay of $X was processed"
- "pre-authorized payment to X was deducted"
- "payment to X was deducted"
- "payment was credited to your account" (payment made to credit card)
- "Bill Payment"

Return a JSON object with a single key "payments" containing an array of payment objects.
Only include actual bill payments (money leaving account or credit card payments), not transfers or income.
Note: "payment was credited to your account" typically indicates a credit card payment.
For refunds/deposits, look for context clues to distinguish from actual bill payments.

Example JSON Object:
{{
  "payments": [
    {{"category": "Rent", "amount": 1500.00, "description": "Monthly rent payment to landlord", "message_index": 0}}
  ]
}}

If no bill payments found, return empty array: {{ "payments": [] }}'''

        response = self.openai.responses.create(
            model=OPENAI_MODEL,
            instructions="You are a financial analyst that extracts bill payment information from transaction messages. Return only valid JSON.",
            input=prompt,
            reasoning={"effort": "minimal"},
            text={"format": {"type": "json_object"}}
        )
        
        # Parse response
        try:
            result = json.loads(response.output_text)
            payments_data = result.get("payments", result) if isinstance(result, dict) else result
            
            if not isinstance(payments_data, list):
                payments_data = [payments_data] if payments_data else []
            
            payments = []
            for p in payments_data:
                if not isinstance(p, dict):
                    continue
                idx = p.get("message_index", 0)
                if idx < len(messages):
                    msg = messages[idx]
                    
                    # Get payment date from AI or fallback to message date
                    ai_date = p.get("payment_date")
                    if not ai_date:
                        # Fallback to message date (formatted as MM/DD/YYYY for consistency)
                        msg_date_obj = datetime.fromisoformat(msg["date"])
                        payment_date = msg_date_obj.strftime("%m/%d/%Y")
                    else:
                        payment_date = ai_date

                    payments.append(Payment(
                        message_id=msg["id"],
                        date=datetime.fromisoformat(msg["date"]),
                        category=p.get("category", "Unknown"),
                        amount=float(p["amount"]) if p.get("amount") else None,
                        description=p.get("description", ""),
                        raw_message=msg["content"],
                        payment_date=payment_date
                    ))
            
            return payments
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            print(f"⚠️ Error parsing AI response: {e}")
            return []
    
    def generate_ai_report(self) -> str:
        """Generate a bill payment summary report."""
        # Get last 2 months of payments
        now = datetime.now()
        current = (now.year, now.month)
        prev = (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)
        
        current_payments = self._get_payments_for_month(*current)
        prev_payments = self._get_payments_for_month(*prev)
        
        prev_name = datetime(*prev, 1).strftime("%B %Y")
        curr_name = datetime(*current, 1).strftime("%B %Y")
        
        def format_section(payments, month_name):
            """Format a month's bills showing status for each category."""
            # Build a map of detected category -> payment info
            paid_map = {}
            for p in payments:
                cat = p['category']
                if cat not in paid_map:  # Keep first payment if duplicates
                    paid_map[cat] = p
            
            def find_payment(config_category):
                """Find a payment matching this config category."""
                # Try exact match first
                if config_category in paid_map:
                    return paid_map[config_category]
                # Try matching by prefix (e.g., "Rent" matches "Rent (LANDLORD-123)")
                for detected_cat, payment in paid_map.items():
                    if config_category.startswith(detected_cat) or detected_cat.startswith(config_category.split(' (')[0]):
                        return payment
                return None
            
            lines = [f"**{month_name}**"]
            for category in BILL_CATEGORIES:
                payment = find_payment(category)
                if payment:
                    amt = f"${payment['amount']:.2f}" if payment['amount'] is not None else ""
                    date = payment.get('payment_date', '')
                    if amt and date:
                        lines.append(f"- {category}: ✅ {amt} ({date})")
                    elif amt:
                        lines.append(f"- {category}: ✅ {amt}")
                    else:
                        lines.append(f"- {category}: ✅")
                else:
                    lines.append(f"- {category}: ❌")
            
            return "\n".join(lines)
        
        # Build the report
        report_parts = [
            "📊 **Bill Payment Summary**\n",
            format_section(prev_payments, prev_name),
            "",
            format_section(current_payments, curr_name)
        ]
        
        return "\n".join(report_parts)
    
    # ─────────────────────────────────────────────────────────────
    # Database Operations
    # ─────────────────────────────────────────────────────────────
    
    def save_payment(self, payment: Payment) -> bool:
        """Save payment to database. Returns False if already exists."""
        conn = sqlite3.connect(PAYMENTS_DB_PATH)
        try:
            conn.execute(
                "INSERT INTO payments (message_id, date, category, amount, description, raw_message, payment_date) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (payment.message_id, payment.date.isoformat(), payment.category, 
                 payment.amount, payment.description, payment.raw_message, payment.payment_date)
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()
    
    def _get_payments_for_month(self, year: int, month: int) -> List[dict]:
        """Get payments for a specific month based on payment_date."""
        # Format month patterns for matching payment_date (stored as MM/DD/YYYY)
        month_str = f"{month:02d}"
        year_str = str(year)
        # Also match 2-digit year format
        year_short = year_str[-2:]
        
        conn = sqlite3.connect(PAYMENTS_DB_PATH)
        conn.row_factory = sqlite3.Row
        # Match payment_date like "01/XX/2026" or "01/XX/26"
        rows = conn.execute(
            """SELECT * FROM payments 
               WHERE (payment_date LIKE ? OR payment_date LIKE ?)
               ORDER BY payment_date""",
            (f"{month_str}/%/{year_str}", f"{month_str}/%/{year_short}")
        ).fetchall()
        conn.close()
        
        return [dict(r) for r in rows]
    
    # ─────────────────────────────────────────────────────────────
    # Main Commands
    # ─────────────────────────────────────────────────────────────
    
    def scan(self, days: int = 30) -> tuple:
        """Scan Discord messages and detect payments using AI."""
        print(f"📥 Fetching messages from Discord...")
        messages = self.get_discord_messages(days_back=days)
        print(f"   Found {len(messages)} messages")
        
        if not messages:
            return 0, 0
        
        print(f"🤖 Analyzing with AI...")
        payments = self.analyze_messages_with_ai(messages)
        print(f"   Detected {len(payments)} payments")
        
        added, skipped = 0, 0
        for p in payments:
            if self.save_payment(p):
                added += 1
                print(f"   (OK) {p.category}: ${p.amount:.2f}" if p.amount else f"   (OK) {p.category}")
            else:
                skipped += 1
        
        return added, skipped
    
    def report(self) -> str:
        """Generate AI summary report."""
        print("🤖 Generating AI report...")
        return self.generate_ai_report()
    
    def run_daily(self):
        # """Run daily scan and post report. """
        print(f"\n{'='*50}")
        print(f"  Bill Tracker - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        print(f"{'='*50}\n")
        
        # Scan current + last month (45 days covers both)
        added, skipped = self.scan(days=45)
        print(f"\n   Added: {added}, Already tracked: {skipped}")
        
        # Generate and post report
        report = self.report()
        print(f"\n📊 Posting report to Discord...")
        self.post_to_discord(report)
        
        # Backup to S3
        self.backup_to_s3()
        
        print("(OK) Done!")

    def backup_to_s3(self):
        """Backup the database to S3 bucket."""
        if not all([AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, S3_BUCKET_NAME]):
            print("⚠️ AWS credentials or S3 bucket not configured. Skipping backup.")
            return

        print(f"\n☁️ Backing up database to S3 ({S3_BUCKET_NAME})...")
        s3_client = boto3.client(
            's3',
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION
        )

        try:
            file_name = os.path.basename(PAYMENTS_DB_PATH)
            # Use a simple key or maybe add a timestamp if they want versioning, 
            # but user asked for "copy statement", implying sync/overwrite or simple backup.
            # I will just overwrite 'payments.db' to keep it simple as a current state backup,
            # but maybe a timestamped one is safer? User said "database gets copied", 
            # usually implies preserving the state. Let's do latest + timestamped for safety? 
            # User request: "after every run, the database gets copied to AWS S3 Bucket"
            # I'll upload as 'payments.db' (latest) and 'backups/YYY-MM-DD/payments_YYYY-MM-DD.db' for history.
            
            # 1. Upload as 'payments.db' (Current)
            s3_client.upload_file(PAYMENTS_DB_PATH, S3_BUCKET_NAME, file_name)
            
            # 2. Upload with timestamp (History)
            timestamp = datetime.now().strftime('%Y-%m-%d')
            history_name = f"backups/{timestamp}/payments_{timestamp}.db"
            s3_client.upload_file(PAYMENTS_DB_PATH, S3_BUCKET_NAME, history_name)
            
            print(f"   (OK) Uploaded {file_name} and {history_name}")
            
        except ClientError as e:
            print(f"❌ Failed to upload to S3: {e}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Financial Bill Tracker Bot with AI")
    parser.add_argument("command", choices=["scan", "report", "run"], 
                        help="scan=detect payments, report=generate summary, run=both + post to Discord")
    parser.add_argument("--days", type=int, default=30, help="Days to scan back")
    args = parser.parse_args()
    
    bot = BillTrackerBot()
    
    if args.command == "scan":
        added, skipped = bot.scan(days=args.days)
        print(f"\nTotal: {added} added, {skipped} skipped")
    elif args.command == "report":
        print(bot.report())
    elif args.command == "run":
        bot.run_daily()


if __name__ == "__main__":
    main()
