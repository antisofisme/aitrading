-- ================================================================
-- External Data Tables - Economic Calendar, FRED, Commodities
-- SUHO Trading System - ML Feature Context Data
-- ================================================================
-- Purpose: Store external data for ML model context
-- Storage: PostgreSQL (operational queries)
-- Note: Same data also in ClickHouse for analytics
-- ================================================================

\c suho_trading;

-- ================================================================
-- Table 1: Economic Calendar (TradingView)
-- ================================================================
CREATE TABLE IF NOT EXISTS public.external_economic_calendar (
    -- Primary timestamp (event release time)
    event_time TIMESTAMPTZ NOT NULL,

    -- Event details
    currency VARCHAR(10) NOT NULL,
    event_name VARCHAR(255) NOT NULL,
    impact VARCHAR(10) CHECK (impact IN ('low', 'medium', 'high')),

    -- Values
    forecast VARCHAR(50),
    previous VARCHAR(50),
    actual VARCHAR(50),

    -- Metadata
    scraped_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Primary key
    PRIMARY KEY (event_time, currency, event_name)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_economic_calendar_currency
    ON external_economic_calendar (currency, event_time DESC);

CREATE INDEX IF NOT EXISTS idx_economic_calendar_impact
    ON external_economic_calendar (impact, event_time DESC);

COMMENT ON TABLE external_economic_calendar IS 'Economic calendar events from TradingView';

-- ================================================================
-- Table 2: FRED Economic Indicators
-- ================================================================
CREATE TABLE IF NOT EXISTS public.external_fred_indicators (
    -- Primary timestamp (release time)
    release_time TIMESTAMPTZ NOT NULL,

    -- Indicator details
    series_id VARCHAR(50) NOT NULL,
    series_name VARCHAR(255) NOT NULL,

    -- Value
    value DOUBLE PRECISION NOT NULL,
    unit VARCHAR(50),

    -- Metadata
    scraped_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Primary key
    PRIMARY KEY (release_time, series_id)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_fred_indicators_series
    ON external_fred_indicators (series_id, release_time DESC);

COMMENT ON TABLE external_fred_indicators IS 'FRED economic indicators (GDP, Unemployment, CPI, etc.)';

-- ================================================================
-- Table 3: Commodity Prices (Yahoo Finance)
-- ================================================================
CREATE TABLE IF NOT EXISTS public.external_commodity_prices (
    -- Primary timestamp (price time)
    price_time TIMESTAMPTZ NOT NULL,

    -- Commodity details
    symbol VARCHAR(20) NOT NULL,
    commodity_name VARCHAR(100) NOT NULL,

    -- Price data
    price NUMERIC(18,5) NOT NULL,
    currency VARCHAR(10) NOT NULL DEFAULT 'USD',
    change_pct DOUBLE PRECISION,
    volume BIGINT,

    -- Metadata
    scraped_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Primary key
    PRIMARY KEY (price_time, symbol)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_commodity_prices_symbol
    ON external_commodity_prices (symbol, price_time DESC);

COMMENT ON TABLE external_commodity_prices IS 'Commodity prices from Yahoo Finance (Gold, Oil, etc.)';

-- Success message
DO $$
BEGIN
    RAISE NOTICE '✅ External data tables created:';
    RAISE NOTICE '   - external_economic_calendar';
    RAISE NOTICE '   - external_fred_indicators';
    RAISE NOTICE '   - external_commodity_prices';
END $$;
