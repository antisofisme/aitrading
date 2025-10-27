-- ================================================================
-- ClickHouse Database Initialization
-- SUHO Trading System - Analytics Database
-- ================================================================
-- This script creates the analytics database for ClickHouse
-- Runs automatically on first container startup
-- ================================================================

-- Create analytics database
CREATE DATABASE IF NOT EXISTS suho_analytics;

-- Success message (ClickHouse doesn't support DO blocks, use SELECT)
SELECT 'Database suho_analytics created successfully' AS status;
