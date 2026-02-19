# =============================================================================
# Nomad Agent Configuration - SUHO Trading System
# Single node: server + client on same VPS
# =============================================================================

datacenter = "dc1"
data_dir   = "/opt/nomad/data"

# --- Server Configuration ---
server {
  enabled          = true
  bootstrap_expect = 1  # Single node cluster
}

# --- Client Configuration ---
client {
  enabled = true

  # ========================
  # Database Host Volumes
  # ========================
  host_volume "postgresql_data" {
    path      = "/opt/suho/data/postgresql"
    read_only = false
  }

  host_volume "clickhouse_data" {
    path      = "/opt/suho/data/clickhouse"
    read_only = false
  }

  host_volume "clickhouse_logs" {
    path      = "/opt/suho/data/clickhouse-logs"
    read_only = false
  }

  host_volume "dragonflydb_data" {
    path      = "/opt/suho/data/dragonflydb"
    read_only = false
  }

  host_volume "weaviate_data" {
    path      = "/opt/suho/data/weaviate"
    read_only = false
  }

  host_volume "arangodb_data" {
    path      = "/opt/suho/data/arangodb"
    read_only = false
  }

  host_volume "arangodb_apps" {
    path      = "/opt/suho/data/arangodb-apps"
    read_only = false
  }

  # ========================
  # Messaging Host Volumes
  # ========================
  host_volume "nats_data" {
    path      = "/opt/suho/data/nats"
    read_only = false
  }

  # ========================
  # Proxy Host Volumes
  # ========================
  host_volume "warp_data" {
    path      = "/opt/suho/data/warp"
    read_only = false
  }

  # ========================
  # Database Init Scripts (read-only)
  # ========================
  host_volume "pg_init_scripts" {
    path      = "/opt/suho/init/postgresql"
    read_only = true
  }

  host_volume "ch_init_scripts" {
    path      = "/opt/suho/init/clickhouse"
    read_only = true
  }

  # ========================
  # Application Volumes
  # ========================
  host_volume "app_configs" {
    path      = "/opt/suho/configs"
    read_only = true
  }

  host_volume "app_logs" {
    path      = "/opt/suho/logs"
    read_only = false
  }

  host_volume "app_data" {
    path      = "/opt/suho/app-data"
    read_only = false
  }
}

# --- Docker Plugin ---
plugin "docker" {
  config {
    allow_privileged = true  # Required for WARP (NET_ADMIN capability)

    allow_caps = [
      "audit_write", "chown", "dac_override", "fowner", "fsetid",
      "kill", "mknod", "net_bind_service", "net_admin", "setfcap",
      "setgid", "setpcap", "setuid", "sys_chroot",
    ]

    volumes {
      enabled = true
    }
  }
}

# --- Consul Integration ---
consul {
  address = "127.0.0.1:8500"
}
