-- ================================================================
-- Historical Ticks Table - Dukascopy Historical Data
-- SUHO Trading System - Long-term Tick Storage
-- ================================================================
-- Purpose: Store historical tick data from Dukascopy downloads
-- Retention: Unlimited (compressed storage)
-- Source: dukascopy-historical-downloader service
-- ================================================================

-- Create historical_ticks table
CREATE TABLE IF NOT EXISTS suho_analytics.historical_ticks
(
    -- Primary timestamp
    time DateTime64(3, 'UTC') NOT NULL,

    -- Symbol identifier
    symbol String NOT NULL,

    -- Price data (core: bid/ask only, spread calculated on-the-fly)
    bid Decimal(18,5) NOT NULL,
    ask Decimal(18,5) NOT NULL,

    -- Precision timestamp (unix milliseconds)
    timestamp_ms UInt64 NOT NULL,

    -- Metadata
    ingested_at DateTime64(3, 'UTC') NOT NULL
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(time)
ORDER BY (symbol, time)
SETTINGS index_granularity = 8192;

-- Table comments
SELECT 'Table historical_ticks created successfully' AS status;
SELECT 'Retention: Unlimited (compressed long-term storage)' AS info;
SELECT 'Source: Dukascopy historical downloads' AS source;
