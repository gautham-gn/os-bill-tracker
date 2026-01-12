FROM python:3.12-slim-bookworm

# Install UV package manager
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Set working directory
WORKDIR /app

# Enable bytecode compilation
ENV UV_COMPILE_BYTECODE=1

# Install system dependencies (if any needed for sqlite3 or others)
# RUN apt-get update && apt-get install -y sqlite3 && rm -rf /var/lib/apt/lists/*

# Copy dependency definition files
COPY pyproject.toml uv.lock ./

# Install dependencies
RUN uv sync --frozen --no-install-project

# Copy project files
COPY . .

# Create data directory (will be mounted over by volume but good to have)
RUN mkdir -p data

# Default command: Run the bot in 'run' mode (scan + report)
# This is suitable for a Cron Job execution
CMD ["uv", "run", "python", "bot.py", "run"]
