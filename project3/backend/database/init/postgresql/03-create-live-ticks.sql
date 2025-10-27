-- ================================================================
-- Live Ticks Table - Real-time Tick Data
-- SUHO Trading System - Polygon.io Live WebSocket
-- ================================================================
-- Purpose: Store real-time bid/ask quotes from Polygon Live
-- Retention: 3 days (auto-cleanup via TimescaleDB retention policy)
-- Source: polygon-live-collector service
-- ================================================================

\c suho_trading;

-- Create live_ticks table
CREATE TABLE IF NOT EXISTS public.live_ticks (
    -- Primary timestamp (TimescaleDB partition key)
    time TIMESTAMPTZ NOT NULL,

    -- Symbol identifier
    symbol VARCHAR(20) NOT NULL,

    -- Price data (core: bid/ask only, spread calculated on-the-fly)
    bid NUMERIC(18,5) NOT NULL,
    ask NUMERIC(18,5) NOT NULL,

    -- Precision timestamp (unix milliseconds)
    timestamp_ms BIGINT NOT NULL,

    -- Metadata
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Composite primary key
    PRIMARY KEY (time, symbol)
);

-- Convert to TimescaleDB hypertable
SELECT create_hypertable(
    'live_ticks',
    'time',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Create indexes for fast queries
CREATE INDEX IF NOT EXISTS idx_live_ticks_symbol_time
    ON live_ticks (symbol, time DESC);

CREATE INDEX IF NOT EXISTS idx_live_ticks_timestamp_ms
    ON live_ticks (timestamp_ms DESC);

-- Enable compression (compress chunks older than 1 day)
ALTER TABLE live_ticks SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol',
    timescaledb.compress_orderby = 'time DESC'
);

-- Add compression policy (compress after 1 day)
SELECT add_compression_policy(
    'live_ticks',
    INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Add retention policy (drop chunks older than 3 days)
SELECT add_retention_policy(
    'live_ticks',
    INTERVAL '3 days',
    if_not_exists => TRUE
);

-- Table comments
COMMENT ON TABLE live_ticks IS 'Real-time tick data from Polygon Live (3-day retention)';
COMMENT ON COLUMN live_ticks.time IS 'Primary timestamp (UTC)';
COMMENT ON COLUMN live_ticks.symbol IS 'Trading pair (EUR/USD, XAU/USD, etc.)';
COMMENT ON COLUMN live_ticks.bid IS 'Bid price';
COMMENT ON COLUMN live_ticks.ask IS 'Ask price';
COMMENT ON COLUMN live_ticks.timestamp_ms IS 'Unix timestamp milliseconds (precision)';
COMMENT ON COLUMN live_ticks.ingested_at IS 'Data ingestion timestamp';

-- Success message
DO $$
BEGIN
    RAISE NOTICE '✅ Table live_ticks created (TimescaleDB hypertable)';
    RAISE NOTICE '   - Retention: 3 days (auto-cleanup)';
    RAISE NOTICE '   - Compression: After 1 day';
    RAISE NOTICE '   - Partitioning: 1 day chunks';
END $$;
