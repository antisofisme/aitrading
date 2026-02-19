#!/usr/bin/env bash
# =============================================================================
# SUHO Trading - Build All Docker Images
# Builds custom service images from Dockerfiles
# Usage: bash build-images.sh [--no-cache]
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="${SCRIPT_DIR}/../.."
NO_CACHE="${1:-}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()  { echo -e "${GREEN}[BUILD]${NC} $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
err()  { echo -e "${RED}[ERROR]${NC} $*"; }

CACHE_FLAG=""
if [[ "$NO_CACHE" == "--no-cache" ]]; then
  CACHE_FLAG="--no-cache"
  warn "Building without cache"
fi

cd "$BACKEND_DIR"

# Track results
SUCCEEDED=()
FAILED=()

build_image() {
  local name="$1"
  local dockerfile="$2"
  local context="${3:-.}"

  log "Building ${name}..."
  if docker build $CACHE_FLAG -t "${name}:latest" -f "$dockerfile" "$context" 2>&1; then
    SUCCEEDED+=("$name")
    log "${name} built successfully"
  else
    FAILED+=("$name")
    err "Failed to build ${name}"
  fi
}

# =============================================================================
# Core Infrastructure
# =============================================================================
log "=== Building Core Infrastructure ==="

build_image "suho-central-hub" \
  "01-core-infrastructure/central-hub/Dockerfile"

build_image "suho-api-gateway" \
  "01-core-infrastructure/api-gateway/Dockerfile.offline"

# =============================================================================
# Data Ingestion
# =============================================================================
log "=== Building Data Ingestion ==="

build_image "suho-polygon-live" \
  "00-data-ingestion/polygon-live-collector/Dockerfile"

build_image "suho-polygon-historical" \
  "00-data-ingestion/polygon-historical-downloader/Dockerfile"

build_image "suho-dukascopy-historical" \
  "00-data-ingestion/dukascopy-historical-downloader/Dockerfile"

build_image "suho-external-collector" \
  "00-data-ingestion/external-data-collector/Dockerfile"

# =============================================================================
# Data Processing
# =============================================================================
log "=== Building Data Processing ==="

build_image "suho-data-bridge" \
  "02-data-processing/data-bridge/Dockerfile"

build_image "suho-tick-aggregator" \
  "02-data-processing/tick-aggregator/Dockerfile"

build_image "suho-feature-engineering" \
  "02-data-processing/feature-engineering-service/Dockerfile"

# =============================================================================
# Summary
# =============================================================================
echo ""
echo "============================================="
echo "  Build Summary"
echo "============================================="
echo ""

if [[ ${#SUCCEEDED[@]} -gt 0 ]]; then
  log "Succeeded (${#SUCCEEDED[@]}):"
  for img in "${SUCCEEDED[@]}"; do
    echo -e "  ${GREEN}✓${NC} ${img}"
  done
fi

if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo ""
  err "Failed (${#FAILED[@]}):"
  for img in "${FAILED[@]}"; do
    echo -e "  ${RED}✗${NC} ${img}"
  done
  echo ""
  err "Some images failed to build. Fix errors and retry."
  exit 1
fi

echo ""
log "All ${#SUCCEEDED[@]} images built successfully!"
echo ""
echo "Built images:"
docker images --filter "reference=suho-*" --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}\t{{.CreatedSince}}"
echo "============================================="
