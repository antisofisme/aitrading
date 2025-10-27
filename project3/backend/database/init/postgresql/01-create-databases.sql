-- ================================================================
-- PostgreSQL Database Initialization
-- SUHO Trading System - Database Schema as Code
-- ================================================================
-- This script creates all databases for the SUHO trading system
-- Runs automatically on first container startup
-- ================================================================

-- Create main trading database
CREATE DATABASE suho_trading;

-- Connect to suho_trading for further setup
\c suho_trading;

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";      -- UUID generation
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";  -- Query monitoring
CREATE EXTENSION IF NOT EXISTS "btree_gin";      -- GIN index support

-- Create schema
CREATE SCHEMA IF NOT EXISTS public;

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE suho_trading TO suho_admin;
GRANT ALL PRIVILEGES ON SCHEMA public TO suho_admin;

-- Success message
DO $$
BEGIN
    RAISE NOTICE '✅ Database suho_trading created successfully';
END $$;
