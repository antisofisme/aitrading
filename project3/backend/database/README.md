# Database Schema Management

**Database Schema as Code** for SUHO Trading System

## Overview

This directory contains **version-controlled database schemas** for automatic initialization. These SQL files serve as the **single source of truth** for disaster recovery and database setup.

### Why This Exists

**Problem**: When PostgreSQL or ClickHouse is reinstalled or lost, all tables and schemas disappear.

**Solution**: Store schemas in Git (SQL files) → Auto-execute on container startup → All tables created automatically.

Benefits:
- ✅ **Disaster Recovery**: Restore database schema from Git after data loss
- ✅ **Version Control**: Track schema changes over time
- ✅ **Infrastructure as Code**: Schemas are code, not manual SQL commands
- ✅ **Automatic Setup**: New environments setup instantly
- ✅ **Consistency**: Same schema across dev/staging/production

## Directory Structure

```
database/
├── init/
│   ├── postgresql/                    # PostgreSQL initialization scripts
│   │   ├── 01-create-databases.sql    # Create suho_trading database
│   │   ├── 02-create-timescaledb-extension.sql  # Enable TimescaleDB
│   │   ├── 03-create-live-ticks.sql   # Real-time tick data (3-day retention)
│   │   ├── 04-create-external-tables.sql  # Economic calendar, FRED, commodities
│   │   └── 05-create-central-hub-tables.sql  # Service registry, configs, health
│   │
│   └── clickhouse/                    # ClickHouse initialization scripts
│       ├── 01-create-database.sql     # Create suho_analytics database
│       ├── 02-create-historical-ticks.sql  # Historical tick data (unlimited retention)
│       ├── 03-create-aggregates.sql   # OHLCV candles (live + historical)
│       └── 04-create-external-tables.sql  # External data for ML
│
└── README.md                          # This file
```

## Automatic Initialization

### How It Works

Docker containers automatically execute SQL files in `/docker-entrypoint-initdb.d/` on **first startup**:

```
1. Container starts (first time only)
2. Check if database initialized (via marker file)
3. If NOT initialized:
   - Execute all *.sql files in alphabetical order
   - Create all tables, indexes, partitions
   - Set retention policies, compression
4. Mark as initialized
5. Never run again (unless data volume deleted)
```

### Execution Order

Scripts run in **alphabetical order** (important!):

**PostgreSQL**:
1. `01-create-databases.sql` → Create `suho_trading` database
2. `02-create-timescaledb-extension.sql` → Enable TimescaleDB
3. `03-create-live-ticks.sql` → Create `live_ticks` hypertable
4. `04-create-external-tables.sql` → Create external data tables
5. `05-create-central-hub-tables.sql` → Create Central Hub tables

**ClickHouse**:
1. `01-create-database.sql` → Create `suho_analytics` database
2. `02-create-historical-ticks.sql` → Create `historical_ticks` table
3. `03-create-aggregates.sql` → Create `live_aggregates`, `historical_aggregates`
4. `04-create-external-tables.sql` → Create external data tables

## Database Tables Created

### PostgreSQL (suho_trading)

| Table | Purpose | Retention | Engine |
|-------|---------|-----------|--------|
| **live_ticks** | Real-time tick data from Polygon Live | 3 days | TimescaleDB Hypertable |
| **external_economic_calendar** | Economic events (TradingView) | Unlimited | PostgreSQL |
| **external_fred_indicators** | FRED economic indicators | Unlimited | PostgreSQL |
| **external_commodity_prices** | Commodity prices (Yahoo Finance) | Unlimited | PostgreSQL |
| **service_registry** | Microservice coordination (Central Hub) | Unlimited | PostgreSQL |
| **service_configs** | Operational configs (Infrastructure as Code) | Unlimited | PostgreSQL |
| **health_metrics** | Service health monitoring | Unlimited | PostgreSQL |

### ClickHouse (suho_analytics)

| Table | Purpose | Retention | Engine |
|-------|---------|-----------|--------|
| **historical_ticks** | Historical tick data (Dukascopy) | Unlimited | MergeTree |
| **live_aggregates** | OHLCV candles from live ticks (7 timeframes) | 7 days | MergeTree |
| **historical_aggregates** | OHLCV candles from historical ticks | Unlimited | MergeTree |
| **external_economic_calendar** | Economic events (analytics) | Unlimited | ReplacingMergeTree |
| **external_fred_indicators** | FRED indicators (analytics) | Unlimited | ReplacingMergeTree |
| **external_commodity_prices** | Commodity prices (analytics) | Unlimited | ReplacingMergeTree |

## Disaster Recovery Procedure

If PostgreSQL or ClickHouse is reinstalled and schemas are lost:

### Method 1: Full Restart (Recommended)

```bash
# 1. Stop all services
docker compose down

# 2. Delete database volumes (THIS DELETES ALL DATA!)
docker volume rm backend_postgres_data
docker volume rm backend_clickhouse_data

# 3. Start containers (init scripts auto-execute)
docker compose up -d suho-postgresql suho-clickhouse

# 4. Verify tables created
docker exec suho-postgresql psql -U suho_admin -d suho_trading -c "\dt"
docker exec suho-clickhouse clickhouse-client --query "SHOW TABLES FROM suho_analytics"

# 5. All tables should be created automatically! ✅
```

### Method 2: Manual Execution (If init didn't run)

```bash
# PostgreSQL
docker exec -i suho-postgresql psql -U suho_admin -d suho_trading < database/init/postgresql/01-create-databases.sql
docker exec -i suho-postgresql psql -U suho_admin -d suho_trading < database/init/postgresql/02-create-timescaledb-extension.sql
docker exec -i suho-postgresql psql -U suho_admin -d suho_trading < database/init/postgresql/03-create-live-ticks.sql
docker exec -i suho-postgresql psql -U suho_admin -d suho_trading < database/init/postgresql/04-create-external-tables.sql
docker exec -i suho-postgresql psql -U suho_admin -d suho_trading < database/init/postgresql/05-create-central-hub-tables.sql

# ClickHouse
docker exec -i suho-clickhouse clickhouse-client --multiquery < database/init/clickhouse/01-create-database.sql
docker exec -i suho-clickhouse clickhouse-client --multiquery < database/init/clickhouse/02-create-historical-ticks.sql
docker exec -i suho-clickhouse clickhouse-client --multiquery < database/init/clickhouse/03-create-aggregates.sql
docker exec -i suho-clickhouse clickhouse-client --multiquery < database/init/clickhouse/04-create-external-tables.sql
```

## Schema Modifications

### Adding New Columns

1. **Edit SQL file** in `database/init/`
2. **Create migration script** (for existing databases)
3. **Commit to Git**

Example migration:

```sql
-- database/migrations/2025-10-21-add-volume-column.sql
ALTER TABLE suho_analytics.live_aggregates
ADD COLUMN IF NOT EXISTS volume UInt64 DEFAULT 0;
```

4. **Apply migration** to existing databases:

```bash
docker exec suho-clickhouse clickhouse-client --multiquery < database/migrations/2025-10-21-add-volume-column.sql
```

### Best Practices

1. **Always edit SQL files first** (not manual ALTER TABLE)
2. **Create migration for existing databases** (separate from init scripts)
3. **Test on dev environment** before production
4. **Commit changes to Git** before applying
5. **Document changes** in commit messages

## Verification

### Check PostgreSQL Tables

```bash
# List all tables
docker exec suho-postgresql psql -U suho_admin -d suho_trading -c "\dt"

# Check live_ticks hypertable
docker exec suho-postgresql psql -U suho_admin -d suho_trading -c "
SELECT * FROM timescaledb_information.hypertables WHERE hypertable_name = 'live_ticks';
"

# Check retention policies
docker exec suho-postgresql psql -U suho_admin -d suho_trading -c "
SELECT * FROM timescaledb_information.jobs WHERE proc_name = 'policy_retention';
"
```

### Check ClickHouse Tables

```bash
# List all tables
docker exec suho-clickhouse clickhouse-client --query "SHOW TABLES FROM suho_analytics"

# Check table schemas
docker exec suho-clickhouse clickhouse-client --query "
DESCRIBE TABLE suho_analytics.live_aggregates FORMAT Vertical
"

# Check table sizes
docker exec suho-clickhouse clickhouse-client --query "
SELECT
    database,
    name as table,
    total_rows,
    formatReadableSize(total_bytes) as size
FROM system.tables
WHERE database = 'suho_analytics'
ORDER BY total_rows DESC
"
```

## Troubleshooting

### Init Scripts Not Running

**Symptoms**: Tables not created after first startup

**Causes**:
1. Database already initialized (volume exists)
2. SQL syntax error
3. Permission issues

**Solutions**:

```bash
# Check if volume already exists (init only runs once!)
docker volume ls | grep postgres_data
docker volume ls | grep clickhouse_data

# If volumes exist, delete them to force re-init
docker compose down
docker volume rm backend_postgres_data backend_clickhouse_data
docker compose up -d

# Check container logs for errors
docker logs suho-postgresql
docker logs suho-clickhouse
```

### Schema Mismatch

**Symptoms**: Application expects columns that don't exist

**Solutions**:

1. Check current schema vs expected:

```bash
# PostgreSQL
docker exec suho-postgresql psql -U suho_admin -d suho_trading -c "\d+ live_ticks"

# ClickHouse
docker exec suho-clickhouse clickhouse-client --query "DESCRIBE TABLE suho_analytics.live_aggregates FORMAT Vertical"
```

2. If mismatch, create migration script and apply
3. Update init scripts for future deployments

## Integration with Config Management

Database schemas work together with operational config management:

```
Infrastructure Layer (Auto-Created):
├── Database Schemas (database/init/*.sql)     ← Schema structure
└── Operational Configs (configs/services/*.yaml)  ← Service settings

Both stored in Git for disaster recovery!
```

**Workflow**:

1. **Fresh Install**: Both schema + configs auto-created
2. **Schema Changes**: Edit SQL → Apply migration → Commit to Git
3. **Config Changes**: Edit YAML → Push to Central Hub → Restart service

## Security Notes

- ❌ **NEVER** commit database credentials to Git
- ✅ Use `.env` file for passwords (not committed)
- ✅ Environment variables for database URLs
- ✅ SQL files contain structure only (no sensitive data)

## Version History

- **v1.0** (2025-10-21): Database Schema as Code implementation
  - Created PostgreSQL init scripts (5 files)
  - Created ClickHouse init scripts (4 files)
  - Automatic initialization on first startup
  - Disaster recovery capability

---

**Questions?** Check the main documentation in `project3/backend/docs/`
