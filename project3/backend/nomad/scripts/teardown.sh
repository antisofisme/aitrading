#!/usr/bin/env bash
# =============================================================================
# SUHO Trading - Stop All Nomad Jobs
# Stops jobs in reverse dependency order
# Usage: bash teardown.sh [--purge]
# =============================================================================
set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()  { echo -e "${GREEN}[TEARDOWN]${NC} $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }

PURGE_FLAG=""
if [[ "${1:-}" == "--purge" ]]; then
  PURGE_FLAG="-purge"
  warn "Purge mode: jobs will be completely removed"
fi

command -v nomad &>/dev/null || { echo "Nomad not found"; exit 1; }

stop_job() {
  local job="$1"
  if nomad job status "$job" &>/dev/null; then
    log "Stopping ${job}..."
    nomad job stop $PURGE_FLAG "$job" 2>/dev/null || warn "${job} may already be stopped"
  else
    warn "${job} not found (skipping)"
  fi
}

# =============================================================================
# Stop in reverse dependency order
# =============================================================================
log "=== Stopping Application Services ==="
stop_job "processing"
stop_job "ingestion"

log "=== Stopping Core Services ==="
stop_job "core"

log "=== Stopping Infrastructure ==="
stop_job "warp"
stop_job "nats"
stop_job "databases"

echo ""
log "All jobs stopped."
echo ""

# Show remaining status
if nomad job status 2>/dev/null | grep -q "running"; then
  warn "Some jobs may still be draining:"
  nomad job status
else
  log "No running jobs."
fi
