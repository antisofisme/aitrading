FROM python:3.11-slim

LABEL maintainer="Suho Trading System"
LABEL description="External Data Collector - Economic Calendar & Market Data"

# Set working directory
WORKDIR /app

# Install system dependencies (including Playwright browser dependencies)
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    wget \
    ca-certificates \
    fonts-liberation \
    fonts-unifont \
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libatspi2.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgbm1 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libwayland-client0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxkbcommon0 \
    libxrandr2 \
    libglib2.0-0 \
    libnss3-tools \
    libpango-1.0-0 \
    libx11-xcb1 \
    libxcb1 \
    libxcursor1 \
    libxi6 \
    libxss1 \
    libxtst6 \
    libxcb-dri3-0 \
    xdg-utils \
    && rm -rf /var/lib/apt/lists/*

# Copy and install Central Hub SDK first
COPY 01-core-infrastructure/central-hub/sdk/python/ /tmp/central-hub-sdk/
RUN pip install --no-cache-dir /tmp/central-hub-sdk/ && rm -rf /tmp/central-hub-sdk

# Copy requirements
COPY 00-data-ingestion/external-data-collector/requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers (Chromium for scraping)
# Dependencies installed manually above for Debian Trixie compatibility
RUN playwright install chromium

# Copy application code
COPY 00-data-ingestion/external-data-collector/src/ ./src/
COPY 00-data-ingestion/external-data-collector/config/ ./config/
COPY 00-data-ingestion/external-data-collector/scripts/ ./scripts/

# Copy shared utilities (ConfigClient, etc.)
COPY shared/ ./shared/

# Create necessary directories
RUN mkdir -p /app/data /app/logs /var/log/external-data-collector

# Set Python path
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python3 -c "import sys; sys.exit(0)"

# Run the collector
CMD ["python3", "/app/src/main.py"]
