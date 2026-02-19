#!/usr/bin/env bash
# =============================================================================
# SUHO Trading - Deploy All Nomad Jobs
# Deploys jobs in dependency order with health check waits
# Usage: bash deploy.sh [--skip-wait]
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
JOBS_DIR="${SCRIPT_DIR}/../jobs"
SKIP_WAIT="${1:-}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log()  { echo -e "${GREEN}[DEPLOY]${NC} $*"; }
warn() { echo -e "${YELLOW}[WAIT]${NC} $*"; }
info() { echo -e "${CYAN}[INFO]${NC} $*"; }
err()  { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

# --- Pre-flight checks ---
command -v nomad &>/dev/null || err "Nomad not found. Run setup-vps.sh first."
nomad server members &>/dev/null || err "Nomad is not running."
consul members &>/dev/null || err "Consul is not running."

wait_for_consul_service() {
  local service="$1"
  local max_wait="${2:-120}"
  local elapsed=0

  warn "Waiting for ${service} to be healthy in Consul (max ${max_wait}s)..."
  while [[ $elapsed -lt $max_wait ]]; do
    local healthy
    healthy=$(consul catalog services 2>/dev/null | grep -c "^${service}$" || true)
    if [[ $healthy -gt 0 ]]; then
      # Check if actually passing health checks
      local passing
      passing=$(consul health checks "$service" 2>/dev/null | grep -c "passing" || true)
      if [[ $passing -gt 0 ]]; then
        log "${service} is healthy!"
        return 0
      fi
    fi
    sleep 5
    elapsed=$((elapsed + 5))
  done

  warn "${service} did not become healthy within ${max_wait}s (continuing anyway)"
  return 0
}

# =============================================================================
# Tier 1: Infrastructure (no dependencies)
# =============================================================================
info "=== Tier 1: Infrastructure ==="

log "Deploying databases..."
nomad job run "${JOBS_DIR}/databases.nomad.hcl"

log "Deploying NATS..."
nomad job run "${JOBS_DIR}/nats.nomad.hcl"

log "Deploying WARP proxy..."
nomad job run "${JOBS_DIR}/warp.nomad.hcl"

if [[ "$SKIP_WAIT" != "--skip-wait" ]]; then
  info "Waiting for Tier 1 services to become healthy..."
  wait_for_consul_service "postgresql" 120
  wait_for_consul_service "clickhouse" 120
  wait_for_consul_service "dragonflydb" 60
  wait_for_consul_service "nats" 60
  wait_for_consul_service "warp" 90
fi

# =============================================================================
# Tier 2: Core Services (depends on databases + NATS)
# =============================================================================
info "=== Tier 2: Core Services ==="

log "Deploying core services (central-hub, api-gateway)..."
nomad job run "${JOBS_DIR}/core.nomad.hcl"

if [[ "$SKIP_WAIT" != "--skip-wait" ]]; then
  info "Waiting for Tier 2 services..."
  wait_for_consul_service "central-hub" 90
  wait_for_consul_service "api-gateway" 90
fi

# =============================================================================
# Tier 3: Application Services (depends on core + databases)
# =============================================================================
info "=== Tier 3: Application Services ==="

log "Deploying data ingestion services..."
nomad job run "${JOBS_DIR}/ingestion.nomad.hcl"

log "Deploying data processing services..."
nomad job run "${JOBS_DIR}/processing.nomad.hcl"

# =============================================================================
# Summary
# =============================================================================
echo ""
echo "============================================="
echo "  SUHO Deployment Complete!"
echo "============================================="
echo ""
nomad job status | head -20
echo ""
info "Consul UI: http://localhost:8500"
info "Nomad UI:  http://localhost:4646"
info "NATS Mon:  http://localhost:8222"
info "API GW:    http://localhost:8000/health"
echo ""
echo "Check individual job status:"
echo "  nomad job status databases"
echo "  nomad job status nats"
echo "  nomad job status warp"
echo "  nomad job status core"
echo "  nomad job status ingestion"
echo "  nomad job status processing"
echo "============================================="
