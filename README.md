# Financial Bill Tracker Discord Bot (with AI)

A Discord bot that automates the tracking of financial transactions using Bank SMS notifications, iPhone Shortcuts, and OpenAI to parse and report expenses.

## How It Works

```mermaid
graph LR
    A[Bank SMS] -->|Trigger| B(iPhone Shortcuts)
    B -->|Webhook| C[Discord Input Channel]
    C -->|Read Messages| D[Python Bot]
    D -->|AI Analysis| E[OpenAI GPT-4o]
    E -->|Structured Data| D
    D -->|Daily Report| F[Discord Report Channel]
```

## Setup Guide

Follow these steps to set up the complete system.

### Step 1: Bank SMS Alerts
Enable **Credit and Debit transaction alerts** in your checking/bank account settings.
- Ensure the bank sends an SMS message every time a transaction occurs.
- Note the phone number(s) these SMS messages come from.

### Step 2: Discord Server Setup
1. Create a new **Discord Server** (or use an existing one).
2. Create two channels:
   - `#transactions-input`: For forwarding SMS messages (raw data).
   - `#reports`: For the bot to post daily summaries.
3. Note the **Channel IDs** for both (Enable Developer Mode in Discord Settings > Advanced to right-click -> Copy ID).

### Step 3: Webhook Setup
1. Go to **Server Settings** > **Integrations** > **Webhooks**.
2. Create a new Webhook.
3. Target the `#transactions-input` channel.
4. **Copy the Webhook URL** - you will need this for the Shortcut.

### Step 4 & 5: iPhone Shortcut Automation
Create an automation to forward SMS to Discord.

1. Open **Shortcuts** app on iPhone > **Automation** > **New Automation**.
2. **Trigger**: "When I receive a Message"
   - Sender: <Select your Bank's SMS Numbers>
3. **Action**: "Get Contents of URL"
   - **URL**: Paste your Discord Webhook URL.
   - **Method**: POST
   - **Headers**:
     - `Content-Type`: `application/json`
   - **Request Body**: JSON
     - Key: `content`
     - Value: Select "Shortcut Input" (This passes the SMS text).
4. Save the automation. Now, every bank SMS will automatically appear in `#transactions-input`.

### Step 6 & 7: Discord Bot Setup
Create the bot that will read these messages and generate reports.

1. Go to the [Discord Developer Portal](https://discord.com/developers/applications).
2. **New Application** > Name it (e.g., "Finance Bot").
3. **Bot** tab > **Add Bot**.
4. **Important**: Under "Privileged Gateway Intents", enable **Message Content Intent**.
5. **Copy Token**: Click "Reset Token" and copy it. You will need this for the `.env` file.
6. **Invite Bot**:
   - Go to **OAuth2** > **URL Generator**.
   - Scopes: `bot`.
   - Permissions: `Read Messages`, `Send Messages`, `Read Message History`.
   - Copy the generated URL and invite the bot to your server.

### Step 8: OpenAI API Key
1. Go to [platform.openai.com](https://platform.openai.com).
2. Create a new API Key.
3. Copy the key for your configuration.

### Step 9: Environment Configuration
Create a `.env` file in the project root with the following variables:

```bash
DISCORD_BOT_TOKEN=your_discord_bot_token_here
DISCORD_CHANNEL_ID=your_input_channel_id_here
DISCORD_REPORT_CHANNEL_ID=your_report_channel_id_here
OPENAI_API_KEY=sk-your_openai_key_here
```

### Step 10: Run the Project
You can run this locally or host it.

#### Commands

```bash
# Install dependencies
uv sync

# Scan messages and detect payments (populates database)
uv run python bot.py scan

# Generate report from database data
uv run python bot.py report

# Run both (Scan + Report) - Best for Cron jobs
uv run python bot.py run
```

### Step 11: Configuration & Customization
To tailor the bot to your specific needs:

1. **Bill Categories**:
   - Open `config.py`.
   - Modify the `BILL_CATEGORIES` list to match the specific bills you want to track (e.g., "Rent", "Netflix", "Car Insurance").
   - You can add specific identifiers (e.g., "Rent (LANDLORD-123)") to help the AI be more accurate.

2. **AI Prompt Customization**:
   - Open `bot.py`.
   - Locate the `analyze_messages_with_ai` function.
   - Modify the `prompt` string if you need to handle specific bank message formats or add custom parsing rules.


---

## 🚀 Deploy to Railway
This project is ready for deployment on [Railway](https://railway.app).

### 1. Setup Service
- Connect your GitHub repository.
- Railway detects the `Dockerfile` automatically.

### 2. Variables
Add these in **Settings > Variables**:
- `DISCORD_BOT_TOKEN`
- `DISCORD_CHANNEL_ID`
- `DISCORD_REPORT_CHANNEL_ID`
- `OPENAI_API_KEY`
- `DATA_DIR` = `/app/data` only if you want to persist data and reduce token usage.

### 3. Persistence (Optional)
To prevent data loss on restarts, mount a volume:
1. **Settings** > **Volumes** > **Add Volume**.
2. Mount Path: `/app/data`.

### 4. Cron Schedule
To run daily at 8 AM UTC:
- **Settings** > **Cron Schedule** > Custom: `0 8 * * *`.

### 5. S3 Backup (Optional)
To enable automatic database backup:
- `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, `S3_BUCKET_NAME`.

## Cost
< ~$0.01 per daily run (using atomic calls to GPT-5-mini).
