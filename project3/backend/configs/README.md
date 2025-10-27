# Configuration Management System

Infrastructure as Code (IaC) for SUHO Trading System

## Overview

This directory contains **version-controlled operational configurations** for all data-ingestion services. These YAML files serve as the **single source of truth** for disaster recovery and config management.

### Why This Exists

**Problem**: When PostgreSQL (Central Hub config store) is reinstalled or lost, all operational configs disappear.

**Solution**: Store configs in Git (YAML) → Push to Central Hub API → PostgreSQL. This provides:
- ✅ **Disaster Recovery**: Restore configs from Git after database loss
- ✅ **Version Control**: Track config changes over time
- ✅ **Infrastructure as Code**: Configs are code, not manual database entries
- ✅ **Audit Trail**: See who changed what and when (Git history)

## Directory Structure

```
configs/
├── services/                          # Service-specific configs
│   ├── dukascopy-historical.yaml      # Dukascopy Historical Downloader
│   ├── polygon-historical.yaml        # Polygon Historical Downloader
│   ├── polygon-live.yaml              # Polygon Live Collector
│   └── external-data-collector.yaml   # External Data Collector
│
├── global/                            # Global shared configs (for reference)
│   ├── messaging.yaml                 # NATS + Kafka settings
│   └── databases.yaml                 # PostgreSQL, ClickHouse, TimescaleDB
│
└── README.md                          # This file

scripts/
├── config_manager.py                  # Base class for config operations
├── push_config.py                     # Push single service config
├── push_all_configs.py                # Batch push all configs
└── export_configs.py                  # Export from Central Hub to YAML
```

## Workflow

### 1. Modify Config (Source of Truth)

Edit YAML file in `configs/services/`:

```bash
# Example: Increase Dukascopy max_concurrent from 5 to 10
vim configs/services/dukascopy-historical.yaml

# Change:
operational:
  download:
    max_concurrent: 10  # Changed from 5
```

### 2. Push to Central Hub

Push updated config to Central Hub API → PostgreSQL:

```bash
# Push single service
python scripts/push_config.py dukascopy-historical --overwrite

# Or push all services at once
python scripts/push_all_configs.py --overwrite
```

### 3. Restart Service

Service will read new config on next startup:

```bash
docker compose restart suho-dukascopy-historical
```

### 4. Verify Config Loaded

Check service logs for config loading:

```bash
docker logs suho-dukascopy-historical | grep "Loaded config from Central Hub"
```

## Scripts Usage

### `push_config.py` - Push Single Service

```bash
# Push without overwrite (safe, will warn if exists)
python scripts/push_config.py dukascopy-historical

# Push with overwrite (replaces existing)
python scripts/push_config.py dukascopy-historical --overwrite

# Use custom Central Hub URL
python scripts/push_config.py polygon-live --central-hub-url http://localhost:8001
```

### `push_all_configs.py` - Batch Push All Services

```bash
# Push all 4 ingestion services
python scripts/push_all_configs.py --overwrite
```

### `export_configs.py` - Export from Central Hub

```bash
# Export all services (backup)
python scripts/export_configs.py --all

# Export single service
python scripts/export_configs.py --service dukascopy-historical-downloader
```

## Disaster Recovery Procedure

If PostgreSQL is reinstalled and configs are lost:

1. **Restore configs from Git** (they're already here!)
2. **Push all configs to Central Hub**:
   ```bash
   python scripts/push_all_configs.py --overwrite
   ```
3. **Restart all services**:
   ```bash
   docker compose restart suho-dukascopy-historical suho-polygon-historical suho-polygon-live suho-external-collector
   ```
4. **Verify configs loaded**:
   ```bash
   docker logs suho-dukascopy-historical | grep "Central Hub"
   ```

## Configuration Hierarchy

Services use **3-tier config priority**:

```
1. Central Hub (PostgreSQL)      ← PRIMARY (pushed from YAML)
   ↓ (if unavailable)
2. Safe Defaults (Python code)   ← FALLBACK (hardcoded in config.py)
   ↓ (always applied)
3. Environment Variables          ← INFRASTRUCTURE (docker-compose.yml)
```

### What Goes Where?

- **YAML (this directory)**: Operational settings (rate limits, intervals, symbols)
- **Environment Variables**: Infrastructure (NATS_URL, KAFKA_BROKERS, DB credentials)
- **Secrets (.env)**: API keys, passwords (NEVER in YAML or Git!)
- **Safe Defaults**: Last resort fallback if Central Hub unavailable

## Service Config Examples

### Dukascopy Historical Downloader

```yaml
operational:
  download:
    max_concurrent: 5          # Concurrent downloads
    rate_limit_per_sec: 5      # API rate limit
    retry_attempts: 3          # Retry on failure
    chunk_months: 1            # Download chunk size

  schedule:
    mode: "once"               # once, continuous, scheduled
    check_interval: 3600       # Check every hour
```

### Polygon Live Collector

```yaml
operational:
  websocket:
    enabled: true
    subscription_prefix: "CA"  # Forex quotes
    reconnect_attempts: 5

  rest:
    enabled: true
    poll_interval: 180         # Poll every 3 minutes
```

### External Data Collector

```yaml
operational:
  economic_calendar:
    enabled: true
    source: "tradingview.com"
    scrape_interval: 3600      # 1 hour
    impact_levels:
      - high
      - medium

  backfill:
    enabled: true
    months_back: 24            # 2 years
```

## Best Practices

1. **Always edit YAML first** (not database directly)
2. **Commit changes to Git** before pushing to Central Hub
3. **Test changes on dev environment** before production
4. **Use `--overwrite` flag carefully** (it replaces existing config)
5. **Document changes** in Git commit messages
6. **Export configs regularly** for backup

## Troubleshooting

### Config Not Loading

**Symptoms**: Service logs show "Using safe defaults"

**Solutions**:
1. Check Central Hub is running: `docker ps | grep central-hub`
2. Verify config exists: `python scripts/export_configs.py --service <service-name>`
3. Re-push config: `python scripts/push_config.py <service-name> --overwrite`
4. Restart service: `docker compose restart suho-<service-name>`

### Push Failed - Connection Refused

**Symptoms**: "Cannot connect to Central Hub: http://localhost:8000"

**Solutions**:
1. Check Central Hub container: `docker ps | grep central-hub`
2. Check Central Hub logs: `docker logs suho-central-hub`
3. Verify port mapping: Central Hub should be on port 8000
4. Use correct URL: `--central-hub-url http://localhost:8000`

### Overwrite Warning

**Symptoms**: "Config already exists, use --overwrite"

**Solutions**:
1. If you want to update: Add `--overwrite` flag
2. If unsure: Export current config first: `python scripts/export_configs.py --service <service-name>`
3. Compare differences before overwriting

## Security Notes

- ❌ **NEVER** store secrets in YAML files (API keys, passwords)
- ✅ Use `.env` file for secrets (not committed to Git)
- ✅ Environment variables for infrastructure (NATS_URL, KAFKA_BROKERS)
- ✅ YAML for operational settings only (rate limits, intervals, symbols)

## Version History

- **v2.0** (2025-10-21): Infrastructure as Code implementation
  - Created YAML configs for all 4 ingestion services
  - Created push/export scripts
  - Disaster recovery capability

---

**Questions?** Check the main documentation in `project3/backend/docs/`
