-- ================================================================
-- Central Hub Tables - Service Registry & Configuration Store
-- SUHO Trading System - Service Coordination & Config Management
-- ================================================================
-- Purpose: Store service registry and operational configurations
-- Storage: PostgreSQL (transactional queries)
-- ================================================================

\c suho_trading;

-- ================================================================
-- Table 1: Service Registry
-- ================================================================
CREATE TABLE IF NOT EXISTS public.service_registry (
    -- Service identification
    service_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    service_name VARCHAR(100) NOT NULL,
    instance_id VARCHAR(100) NOT NULL,

    -- Service details
    service_type VARCHAR(50) NOT NULL,
    version VARCHAR(20),
    host VARCHAR(255),
    port INTEGER,

    -- Status
    status VARCHAR(20) CHECK (status IN ('starting', 'running', 'stopping', 'stopped', 'error')),
    health_status VARCHAR(20) CHECK (health_status IN ('healthy', 'degraded', 'unhealthy', 'unknown')),

    -- Timestamps
    registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_heartbeat TIMESTAMPTZ,
    updated_at TIMESTAMPTZ DEFAULT NOW(),

    -- Metadata
    metadata JSONB,

    -- Unique constraint
    UNIQUE (service_name, instance_id)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_service_registry_name
    ON service_registry (service_name, status);

CREATE INDEX IF NOT EXISTS idx_service_registry_heartbeat
    ON service_registry (last_heartbeat DESC);

CREATE INDEX IF NOT EXISTS idx_service_registry_metadata
    ON service_registry USING GIN (metadata);

COMMENT ON TABLE service_registry IS 'Central Hub service registry for microservice coordination';

-- ================================================================
-- Table 2: Config Store (Infrastructure as Code - Operational Configs)
-- ================================================================
CREATE TABLE IF NOT EXISTS public.service_configs (
    -- Configuration identification
    config_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    service_name VARCHAR(100) NOT NULL UNIQUE,

    -- Configuration data
    config_json JSONB NOT NULL,
    version VARCHAR(20),

    -- Timestamps
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),

    -- Metadata
    created_by VARCHAR(100) DEFAULT 'system',
    updated_by VARCHAR(100) DEFAULT 'system'
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_service_configs_name
    ON service_configs (service_name);

CREATE INDEX IF NOT EXISTS idx_service_configs_updated
    ON service_configs (updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_service_configs_data
    ON service_configs USING GIN (config_json);

COMMENT ON TABLE service_configs IS 'Operational configurations for all services (pushed from YAML files)';
COMMENT ON COLUMN service_configs.config_json IS 'JSONB operational config (pushed from configs/services/*.yaml)';

-- ================================================================
-- Table 3: Health Metrics (Service Monitoring)
-- ================================================================
CREATE TABLE IF NOT EXISTS public.health_metrics (
    -- Metric identification
    metric_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    service_name VARCHAR(100) NOT NULL,
    instance_id VARCHAR(100) NOT NULL,

    -- Metric data
    metric_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    cpu_usage DOUBLE PRECISION,
    memory_usage BIGINT,
    disk_usage BIGINT,
    network_rx BIGINT,
    network_tx BIGINT,

    -- Custom metrics
    custom_metrics JSONB,

    -- Index for time-series queries
    FOREIGN KEY (service_name, instance_id) REFERENCES service_registry(service_name, instance_id) ON DELETE CASCADE
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_health_metrics_service_time
    ON health_metrics (service_name, instance_id, metric_time DESC);

CREATE INDEX IF NOT EXISTS idx_health_metrics_time
    ON health_metrics (metric_time DESC);

COMMENT ON TABLE health_metrics IS 'Service health metrics for monitoring and alerting';

-- Success message
DO $$
BEGIN
    RAISE NOTICE '✅ Central Hub tables created:';
    RAISE NOTICE '   - service_registry (microservice coordination)';
    RAISE NOTICE '   - service_configs (operational configs from YAML)';
    RAISE NOTICE '   - health_metrics (service monitoring)';
    RAISE NOTICE '';
    RAISE NOTICE '💡 Config Management:';
    RAISE NOTICE '   - YAML files in configs/services/ are source of truth';
    RAISE NOTICE '   - Push configs: python scripts/push_config.py <service-name>';
    RAISE NOTICE '   - Configs stored in service_configs table';
END $$;
