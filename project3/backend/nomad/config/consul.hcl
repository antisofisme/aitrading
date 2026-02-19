# =============================================================================
# Consul Agent Configuration - SUHO Trading System
# Single node: server mode with bootstrap
# =============================================================================

datacenter  = "dc1"
data_dir    = "/opt/consul/data"
server      = true
bootstrap   = true
bind_addr   = "0.0.0.0"
client_addr = "0.0.0.0"

# --- UI ---
ui_config {
  enabled = true
}

# --- DNS Configuration ---
dns_config {
  allow_stale = true
  node_ttl    = "10s"

  service_ttl {
    "*" = "5s"
  }
}

# --- Ports ---
ports {
  dns  = 8600
  http = 8500
  grpc = 8502
}
