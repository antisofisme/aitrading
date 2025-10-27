-- ================================================================
-- Aggregates Tables - OHLCV Candles
-- SUHO Trading System - Time-Series Candle Storage
-- ================================================================
-- Purpose: Store aggregated candles for trading analysis and ML
-- Timeframes: 5m, 15m, 30m, 1h, 4h, 1d, 1w
-- ================================================================

-- ================================================================
-- Table 1: live_aggregates (from Polygon Live Ticks)
-- ================================================================
CREATE TABLE IF NOT EXISTS suho_analytics.live_aggregates
(
    -- Primary keys
    time DateTime64(3, 'UTC') NOT NULL,
    symbol String NOT NULL,
    timeframe Enum8('5m'=1, '15m'=2, '30m'=3, '1h'=4, '4h'=5, '1d'=6, '1w'=7) NOT NULL,

    -- OHLC (mid prices: (bid+ask)/2)
    open Decimal(18,5) NOT NULL,
    high Decimal(18,5) NOT NULL,
    low Decimal(18,5) NOT NULL,
    close Decimal(18,5) NOT NULL,

    -- Volume metrics
    tick_count UInt32 NOT NULL,

    -- Spread metrics (aggregated from many ticks, MUST be stored)
    avg_spread Decimal(18,5) NOT NULL,
    max_spread Decimal(18,5) NOT NULL,
    min_spread Decimal(18,5) NOT NULL,

    -- Volatility metrics
    price_range Decimal(18,5) NOT NULL,
    pct_change Decimal(10,5) NOT NULL,

    -- Quality flags
    is_complete UInt8 NOT NULL,

    -- Metadata
    created_at DateTime64(3, 'UTC') NOT NULL
)
ENGINE = MergeTree()
PARTITION BY (toYYYYMM(time), timeframe)
ORDER BY (symbol, timeframe, time)
SETTINGS index_granularity = 8192;

-- ================================================================
-- Table 2: historical_aggregates (from Dukascopy Historical Ticks)
-- ================================================================
CREATE TABLE IF NOT EXISTS suho_analytics.historical_aggregates
(
    -- Primary keys (identical schema to live_aggregates)
    time DateTime64(3, 'UTC') NOT NULL,
    symbol String NOT NULL,
    timeframe Enum8('5m'=1, '15m'=2, '30m'=3, '1h'=4, '4h'=5, '1d'=6, '1w'=7) NOT NULL,

    -- OHLC
    open Decimal(18,5) NOT NULL,
    high Decimal(18,5) NOT NULL,
    low Decimal(18,5) NOT NULL,
    close Decimal(18,5) NOT NULL,

    -- Volume metrics
    tick_count UInt32 NOT NULL,

    -- Spread metrics
    avg_spread Decimal(18,5) NOT NULL,
    max_spread Decimal(18,5) NOT NULL,
    min_spread Decimal(18,5) NOT NULL,

    -- Volatility metrics
    price_range Decimal(18,5) NOT NULL,
    pct_change Decimal(10,5) NOT NULL,

    -- Quality flags
    is_complete UInt8 NOT NULL,

    -- Metadata
    created_at DateTime64(3, 'UTC') NOT NULL
)
ENGINE = MergeTree()
PARTITION BY (toYYYYMM(time), timeframe)
ORDER BY (symbol, timeframe, time)
SETTINGS index_granularity = 8192;

-- Success message
SELECT 'Aggregates tables created successfully' AS status;
SELECT 'Tables: live_aggregates, historical_aggregates' AS tables;
SELECT 'Timeframes: 5m, 15m, 30m, 1h, 4h, 1d, 1w' AS timeframes;
