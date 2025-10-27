-- ================================================================
-- TimescaleDB Extension Setup
-- SUHO Trading System - Time-Series Optimization
-- ================================================================
-- Enable TimescaleDB for high-performance time-series queries
-- ================================================================

\c suho_trading;

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- Success message
DO $$
BEGIN
    RAISE NOTICE '✅ TimescaleDB extension enabled';
    RAISE NOTICE 'ℹ️  Hypertables will be created in next script';
END $$;
