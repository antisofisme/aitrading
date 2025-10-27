-- ================================================================
-- External Data Tables - ML Context Features
-- SUHO Trading System - Economic Calendar, FRED, Commodities
-- ================================================================
-- Purpose: Store external data for ML model context
-- Storage: ClickHouse (analytics queries, unlimited retention)
-- ================================================================

-- ================================================================
-- Table 1: Economic Calendar (TradingView)
-- ================================================================
CREATE TABLE IF NOT EXISTS suho_analytics.external_economic_calendar
(
    -- Primary timestamp (event release time)
    event_time DateTime64(3, 'UTC') NOT NULL,

    -- Event details
    currency String NOT NULL,
    event_name String NOT NULL,
    impact Enum8('low'=1, 'medium'=2, 'high'=3) NOT NULL,

    -- Values
    forecast Nullable(String),
    previous Nullable(String),
    actual Nullable(String),

    -- Metadata (tracking only)
    scraped_at DateTime64(3, 'UTC') NOT NULL
)
ENGINE = ReplacingMergeTree(scraped_at)
PRIMARY KEY (event_time, currency, event_name)
ORDER BY (event_time, currency, event_name)
SETTINGS index_granularity = 8192;

-- ================================================================
-- Table 2: FRED Economic Indicators
-- ================================================================
CREATE TABLE IF NOT EXISTS suho_analytics.external_fred_indicators
(
    -- Primary timestamp (release time)
    release_time DateTime64(3, 'UTC') NOT NULL,

    -- Indicator details
    series_id String NOT NULL,
    series_name String NOT NULL,

    -- Value
    value Float64 NOT NULL,
    unit String,

    -- Metadata
    scraped_at DateTime64(3, 'UTC') NOT NULL
)
ENGINE = ReplacingMergeTree(scraped_at)
PRIMARY KEY (release_time, series_id)
ORDER BY (release_time, series_id)
SETTINGS index_granularity = 8192;

-- ================================================================
-- Table 3: Commodity Prices (Yahoo Finance)
-- ================================================================
CREATE TABLE IF NOT EXISTS suho_analytics.external_commodity_prices
(
    -- Primary timestamp (price time)
    price_time DateTime64(3, 'UTC') NOT NULL,

    -- Commodity details
    symbol String NOT NULL,
    commodity_name String NOT NULL,

    -- Price data
    price Decimal(18,5) NOT NULL,
    currency String NOT NULL,
    change_pct Float64,
    volume UInt64,

    -- Metadata
    scraped_at DateTime64(3, 'UTC') NOT NULL
)
ENGINE = ReplacingMergeTree(scraped_at)
PRIMARY KEY (price_time, symbol)
ORDER BY (price_time, symbol)
SETTINGS index_granularity = 8192;

-- Success message
SELECT 'External data tables created successfully' AS status;
SELECT 'Tables: external_economic_calendar, external_fred_indicators, external_commodity_prices' AS tables;
SELECT 'Engine: ReplacingMergeTree (automatic deduplication)' AS engine;
