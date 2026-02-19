# =============================================================================
# SUHO Trading - Data Processing Services
# Data Bridge (x3 replicas), Tick Aggregator, Feature Engineering
# =============================================================================

job "processing" {
  datacenters = ["dc1"]
  type        = "service"

  # =========================================================================
  # Data Bridge - NATS → TimescaleDB + DragonflyDB + ClickHouse
  # 3 replicas for load balancing
  # =========================================================================
  group "data-bridge" {
    count = 3

    network {
      mode = "host"
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "data-bridge"

      check {
        name     = "data_bridge_health"
        type     = "script"
        command  = "python3"
        args     = ["/app/src/healthcheck.py"]
        interval = "20s"
        timeout  = "15s"
      }
    }

    task "data-bridge" {
      driver = "docker"

      config {
        image        = "suho-data-bridge:latest"
        network_mode = "host"
      }

      template {
        data = <<-EOF
          # --- Service (instance differentiation via NOMAD_ALLOC_INDEX) ---
          INSTANCE_NUMBER={{ env "NOMAD_ALLOC_INDEX" }}
          INSTANCE_ID=data-bridge-{{ env "NOMAD_ALLOC_INDEX" }}
          LOG_LEVEL=INFO

          # --- PostgreSQL ---
          POSTGRES_HOST=localhost
          POSTGRES_PORT=5432
          POSTGRES_DB=suho_trading
          POSTGRES_USER=suho_admin

          # --- DragonflyDB ---
          DRAGONFLY_HOST=localhost
          DRAGONFLY_PORT=6379
          DRAGONFLY_DB=0

          # --- ClickHouse ---
          CLICKHOUSE_HOST=localhost
          CLICKHOUSE_PORT=9000
          CLICKHOUSE_HTTP_PORT=8123
          CLICKHOUSE_DATABASE=suho_analytics
          CLICKHOUSE_USER=suho_analytics

          # --- NATS ---
          NATS_URL=nats://localhost:4222

          # --- Secrets ---
          {{ with nomadVar "nomad/jobs/databases" }}
          POSTGRES_PASSWORD={{ .postgres_password }}
          DRAGONFLY_PASSWORD={{ .dragonfly_password }}
          CLICKHOUSE_PASSWORD={{ .clickhouse_password }}
          {{ end }}
        EOF

        destination = "secrets/data-bridge.env"
        env         = true

        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Wait for all database dependencies
      template {
        data = <<-EOF
          {{- range service "postgresql" }}# PostgreSQL OK{{ end -}}
          {{- range service "clickhouse" }}# ClickHouse OK{{ end -}}
          {{- range service "dragonflydb" }}# DragonflyDB OK{{ end -}}
          {{- range service "nats" }}# NATS OK{{ end -}}
        EOF

        destination = "local/deps.txt"
        change_mode = "noop"

        wait {
          min = "5s"
          max = "60s"
        }
      }

      resources {
        cpu    = 500
        memory = 512
      }
    }
  }

  # =========================================================================
  # Tick Aggregator - Ticks → OHLCV Candles (7 timeframes)
  # =========================================================================
  group "tick-aggregator" {
    count = 1

    network {
      mode = "host"
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "tick-aggregator"

      check {
        name     = "tick_aggregator_health"
        type     = "script"
        command  = "python3"
        args     = ["/app/src/healthcheck.py"]
        interval = "20s"
        timeout  = "15s"
      }
    }

    task "tick-aggregator" {
      driver = "docker"

      config {
        image        = "suho-tick-aggregator:latest"
        network_mode = "host"
      }

      template {
        data = <<-EOF
          # --- Service ---
          INSTANCE_ID=tick-aggregator-1
          LOG_LEVEL=INFO
          PYTHONUNBUFFERED=1

          # --- PostgreSQL ---
          POSTGRES_HOST=localhost
          POSTGRES_PORT=5432
          POSTGRES_DB=suho_trading
          POSTGRES_USER=suho_admin

          # --- ClickHouse ---
          CLICKHOUSE_HOST=localhost
          CLICKHOUSE_PORT=9000
          CLICKHOUSE_DATABASE=suho_analytics
          CLICKHOUSE_USER=suho_analytics

          # --- NATS ---
          NATS_URL=nats://localhost:4222

          # --- Secrets ---
          {{ with nomadVar "nomad/jobs/databases" }}
          POSTGRES_PASSWORD={{ .postgres_password }}
          CLICKHOUSE_PASSWORD={{ .clickhouse_password }}
          {{ end }}
        EOF

        destination = "secrets/tick-agg.env"
        env         = true

        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Wait for databases + NATS
      template {
        data = <<-EOF
          {{- range service "postgresql" }}# PostgreSQL OK{{ end -}}
          {{- range service "clickhouse" }}# ClickHouse OK{{ end -}}
          {{- range service "nats" }}# NATS OK{{ end -}}
        EOF

        destination = "local/deps.txt"
        change_mode = "noop"

        wait {
          min = "5s"
          max = "60s"
        }
      }

      resources {
        cpu    = 500
        memory = 512
      }
    }
  }

  # =========================================================================
  # Feature Engineering - OHLCV → 110 ML Features
  # =========================================================================
  group "feature-engineering" {
    count = 1

    network {
      mode = "host"
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "feature-engineering"

      check {
        name     = "feature_eng_health"
        type     = "script"
        command  = "python3"
        args     = ["/app/src/healthcheck.py"]
        interval = "20s"
        timeout  = "15s"
      }
    }

    task "feature-engineering" {
      driver = "docker"

      config {
        image        = "suho-feature-engineering:latest"
        network_mode = "host"
      }

      template {
        data = <<-EOF
          # --- Service ---
          INSTANCE_ID=feature-engineering-1
          LOG_LEVEL=INFO
          PYTHONUNBUFFERED=1

          # --- ClickHouse (HTTP interface for feature queries) ---
          CLICKHOUSE_HOST=localhost
          CLICKHOUSE_PORT=8123
          CLICKHOUSE_DATABASE=suho_analytics
          CLICKHOUSE_USER=suho_analytics

          # --- Secrets ---
          {{ with nomadVar "nomad/jobs/databases" }}
          CLICKHOUSE_PASSWORD={{ .clickhouse_password }}
          {{ end }}
        EOF

        destination = "secrets/feature-eng.env"
        env         = true

        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Wait for ClickHouse
      template {
        data        = "{{- range service \"clickhouse\" }}# ClickHouse OK{{ end -}}"
        destination = "local/deps.txt"
        change_mode = "noop"

        wait {
          min = "5s"
          max = "60s"
        }
      }

      resources {
        cpu    = 1000
        memory = 1024
      }
    }
  }
}
