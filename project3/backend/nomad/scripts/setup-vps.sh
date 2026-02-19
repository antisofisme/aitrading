#!/usr/bin/env bash
# =============================================================================
# SUHO Trading - VPS Setup Script
# Installs Docker, Nomad, Consul and creates required directories
# Usage: sudo bash setup-vps.sh
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NOMAD_VERSION="1.7.6"
CONSUL_VERSION="1.18.1"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()  { echo -e "${GREEN}[SETUP]${NC} $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
err()  { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

# --- Check root ---
[[ $EUID -ne 0 ]] && err "This script must be run as root (sudo)"

# =============================================================================
# 1. Install Docker
# =============================================================================
if command -v docker &>/dev/null; then
  log "Docker already installed: $(docker --version)"
else
  log "Installing Docker..."
  apt-get update -qq
  apt-get install -y -qq ca-certificates curl gnupg lsb-release

  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg

  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
    https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" \
    > /etc/apt/sources.list.d/docker.list

  apt-get update -qq
  apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

  systemctl enable docker
  systemctl start docker
  log "Docker installed: $(docker --version)"
fi

# =============================================================================
# 2. Install Nomad
# =============================================================================
if command -v nomad &>/dev/null; then
  log "Nomad already installed: $(nomad version)"
else
  log "Installing Nomad ${NOMAD_VERSION}..."
  wget -q "https://releases.hashicorp.com/nomad/${NOMAD_VERSION}/nomad_${NOMAD_VERSION}_linux_amd64.zip" -O /tmp/nomad.zip
  apt-get install -y -qq unzip
  unzip -o /tmp/nomad.zip -d /usr/local/bin/
  rm /tmp/nomad.zip
  nomad version
  log "Nomad installed"
fi

# =============================================================================
# 3. Install Consul
# =============================================================================
if command -v consul &>/dev/null; then
  log "Consul already installed: $(consul version | head -1)"
else
  log "Installing Consul ${CONSUL_VERSION}..."
  wget -q "https://releases.hashicorp.com/consul/${CONSUL_VERSION}/consul_${CONSUL_VERSION}_linux_amd64.zip" -O /tmp/consul.zip
  unzip -o /tmp/consul.zip -d /usr/local/bin/
  rm /tmp/consul.zip
  consul version | head -1
  log "Consul installed"
fi

# =============================================================================
# 4. Create Host Volume Directories
# =============================================================================
log "Creating host volume directories..."

# Database data
dirs=(
  /opt/suho/data/postgresql
  /opt/suho/data/clickhouse
  /opt/suho/data/clickhouse-logs
  /opt/suho/data/dragonflydb
  /opt/suho/data/weaviate
  /opt/suho/data/arangodb
  /opt/suho/data/arangodb-apps
  /opt/suho/data/nats
  /opt/suho/data/warp
  /opt/suho/init/postgresql
  /opt/suho/init/clickhouse
  /opt/suho/configs
  /opt/suho/logs
  /opt/suho/app-data
  /opt/nomad/data
  /opt/consul/data
)

for dir in "${dirs[@]}"; do
  mkdir -p "$dir"
  log "  Created $dir"
done

# =============================================================================
# 5. Copy Database Init Scripts
# =============================================================================
log "Copying database init scripts..."

BACKEND_DIR="${SCRIPT_DIR}/.."
if [[ -d "${BACKEND_DIR}/../database/init/postgresql" ]]; then
  cp -r "${BACKEND_DIR}/../database/init/postgresql/"* /opt/suho/init/postgresql/
  log "  PostgreSQL init scripts copied"
else
  warn "  PostgreSQL init scripts not found at ${BACKEND_DIR}/../database/init/postgresql"
fi

if [[ -d "${BACKEND_DIR}/../database/init/clickhouse" ]]; then
  cp -r "${BACKEND_DIR}/../database/init/clickhouse/"* /opt/suho/init/clickhouse/
  log "  ClickHouse init scripts copied"
else
  warn "  ClickHouse init scripts not found at ${BACKEND_DIR}/../database/init/clickhouse"
fi

# =============================================================================
# 6. Create Systemd Service Files
# =============================================================================
log "Creating systemd service files..."

cat > /etc/systemd/system/consul.service << 'CONSUL_UNIT'
[Unit]
Description=Consul Agent
Documentation=https://www.consul.io/docs/
Requires=network-online.target
After=network-online.target

[Service]
ExecStart=/usr/local/bin/consul agent -config-file=/opt/suho/nomad-config/consul.hcl
ExecReload=/bin/kill -HUP $MAINPID
KillMode=process
Restart=on-failure
RestartSec=5
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
CONSUL_UNIT

cat > /etc/systemd/system/nomad.service << 'NOMAD_UNIT'
[Unit]
Description=Nomad Agent
Documentation=https://www.nomadproject.io/docs/
Wants=consul.service
After=consul.service network-online.target

[Service]
ExecStart=/usr/local/bin/nomad agent -config=/opt/suho/nomad-config/nomad.hcl
ExecReload=/bin/kill -HUP $MAINPID
KillMode=process
Restart=on-failure
RestartSec=5
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
NOMAD_UNIT

# Copy config files
mkdir -p /opt/suho/nomad-config
cp "${SCRIPT_DIR}/../config/nomad.hcl" /opt/suho/nomad-config/
cp "${SCRIPT_DIR}/../config/consul.hcl" /opt/suho/nomad-config/

systemctl daemon-reload

# =============================================================================
# 7. Start Services
# =============================================================================
log "Starting Consul..."
systemctl enable consul
systemctl start consul
sleep 3

log "Starting Nomad..."
systemctl enable nomad
systemctl start nomad
sleep 3

# Verify
consul members && log "Consul is running" || warn "Consul failed to start"
nomad server members && log "Nomad is running" || warn "Nomad failed to start"

# =============================================================================
# 8. Print Next Steps
# =============================================================================
echo ""
echo "============================================="
echo "  SUHO VPS Setup Complete!"
echo "============================================="
echo ""
echo "Next steps:"
echo "  1. Set Nomad Variables (secrets):"
echo "     nomad var put nomad/jobs/databases \\"
echo "       postgres_password=xxx \\"
echo "       clickhouse_password=xxx \\"
echo "       dragonfly_password=xxx \\"
echo "       arango_password=xxx \\"
echo "       arango_jwt_secret=xxx"
echo ""
echo "     nomad var put nomad/jobs/ingestion \\"
echo "       polygon_api_key=xxx \\"
echo "       fred_api_key=xxx \\"
echo "       zai_api_key=xxx \\"
echo "       coingecko_api_key=xxx"
echo ""
echo "     nomad var put nomad/jobs/core \\"
echo "       jwt_secret=xxx \\"
echo "       jwt_expires_in=24h \\"
echo "       jwt_issuer=suho-trading \\"
echo "       jwt_audience=suho-api \\"
echo "       telegram_bot_token=xxx"
echo ""
echo "     nomad var put nomad/jobs/warp \\"
echo "       warp_license_key=xxx"
echo ""
echo "  2. Build Docker images:"
echo "     bash ${SCRIPT_DIR}/build-images.sh"
echo ""
echo "  3. Deploy all jobs:"
echo "     bash ${SCRIPT_DIR}/deploy.sh"
echo ""
echo "  Consul UI: http://localhost:8500"
echo "  Nomad UI:  http://localhost:4646"
echo "============================================="
