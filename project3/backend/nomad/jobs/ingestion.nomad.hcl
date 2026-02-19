# =============================================================================
# SUHO Trading - Data Ingestion Services
# Polygon (live + historical), Dukascopy, External Data Collector
# =============================================================================

job "ingestion" {
  datacenters = ["dc1"]
  type        = "service"

  # =========================================================================
  # Polygon.io Live Collector - Real-time tick data
  # =========================================================================
  group "polygon-live-collector" {
    count = 1

    network {
      mode = "host"
    }

    restart {
      attempts = 5
      delay    = "15s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "polygon-live-collector"

      check {
        name     = "polygon_live_health"
        type     = "script"
        command  = "python3"
        args     = ["/app/src/healthcheck.py"]
        interval = "30s"
        timeout  = "10s"
      }
    }

    task "polygon-live-collector" {
      driver = "docker"

      config {
        image        = "suho-polygon-live:latest"
        network_mode = "host"
      }

      template {
        data = <<-EOF
          # --- Service ---
          INSTANCE_ID=polygon-live-collector-1
          LOG_LEVEL=INFO
          PYTHONUNBUFFERED=1

          # --- NATS ---
          NATS_URL=nats://localhost:4222

          # --- API Key ---
          {{ with nomadVar "nomad/jobs/ingestion" }}
          POLYGON_API_KEY={{ .polygon_api_key }}
          {{ end }}
        EOF

        destination = "secrets/polygon-live.env"
        env         = true

        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Wait for NATS
      template {
        data        = "{{- range service \"nats\" }}# NATS OK{{ end -}}"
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
  # Polygon Historical Downloader - Gap filling (REST API)
  # =========================================================================
  group "polygon-historical-downloader" {
    count = 1

    network {
      mode = "host"
    }

    restart {
      attempts = 3
      delay    = "30s"
      interval = "10m"
      mode     = "fail"
    }

    service {
      name = "polygon-historical-downloader"

      check {
        name     = "polygon_hist_health"
        type     = "script"
        command  = "python3"
        args     = ["/app/src/healthcheck.py"]
        interval = "30s"
        timeout  = "10s"
      }
    }

    task "polygon-historical-downloader" {
      driver = "docker"

      config {
        image        = "suho-polygon-historical:latest"
        network_mode = "host"
      }

      template {
        data = <<-EOF
          # --- Service ---
          INSTANCE_ID=polygon-historical-downloader-1
          LOG_LEVEL=INFO
          PYTHONUNBUFFERED=1

          # --- NATS ---
          NATS_URL=nats://localhost:4222

          # --- ClickHouse ---
          CLICKHOUSE_HOST=localhost
          CLICKHOUSE_PORT=9000
          CLICKHOUSE_DATABASE=suho_analytics
          CLICKHOUSE_USER=suho_analytics

          # --- Download config ---
          HISTORICAL_START_DATE=today-7days
          HISTORICAL_END_DATE=today

          # --- Secrets ---
          {{ with nomadVar "nomad/jobs/ingestion" }}
          POLYGON_API_KEY={{ .polygon_api_key }}
          {{ end }}
          {{ with nomadVar "nomad/jobs/databases" }}
          CLICKHOUSE_PASSWORD={{ .clickhouse_password }}
          {{ end }}
        EOF

        destination = "secrets/polygon-hist.env"
        env         = true

        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Wait for NATS + ClickHouse
      template {
        data = <<-EOF
          {{- range service "nats" }}# NATS OK{{ end -}}
          {{- range service "clickhouse" }}# ClickHouse OK{{ end -}}
        EOF

        destination = "local/deps.txt"
        change_mode = "noop"

        wait {
          min = "5s"
          max = "60s"
        }
      }

      resources {
        cpu    = 1000
        memory = 4096
      }
    }
  }

  # =========================================================================
  # Dukascopy Historical Downloader - Tick data via WARP proxy
  # =========================================================================
  group "dukascopy-historical-downloader" {
    count = 1

    network {
      mode = "host"
    }

    restart {
      attempts = 3
      delay    = "30s"
      interval = "10m"
      mode     = "fail"
    }

    service {
      name = "dukascopy-historical-downloader"

      check {
        name     = "dukascopy_health"
        type     = "script"
        command  = "python3"
        args     = ["-c", "import sys; sys.exit(0)"]
        interval = "30s"
        timeout  = "10s"
      }
    }

    task "dukascopy-historical-downloader" {
      driver = "docker"

      config {
        image        = "suho-dukascopy-historical:latest"
        network_mode = "host"
      }

      template {
        data = <<-EOF
          # --- Service ---
          INSTANCE_ID=dukascopy-historical-1
          LOG_LEVEL=INFO
          PYTHONUNBUFFERED=1

          # --- NATS ---
          NATS_URL=nats://localhost:4222

          # --- ClickHouse ---
          CLICKHOUSE_HOST=localhost
          CLICKHOUSE_PORT=9000
          CLICKHOUSE_USER=suho_analytics

          # --- Proxy (WARP via host networking) ---
          HTTP_PROXY=socks5://localhost:1080
          HTTPS_PROXY=socks5://localhost:1080
          NO_PROXY=localhost,127.0.0.1

          # --- Secrets ---
          {{ with nomadVar "nomad/jobs/databases" }}
          CLICKHOUSE_PASSWORD={{ .clickhouse_password }}
          {{ end }}
        EOF

        destination = "secrets/dukascopy.env"
        env         = true

        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Wait for NATS + ClickHouse + WARP
      template {
        data = <<-EOF
          {{- range service "nats" }}# NATS OK{{ end -}}
          {{- range service "clickhouse" }}# ClickHouse OK{{ end -}}
          {{- range service "warp" }}# WARP OK{{ end -}}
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
        memory = 2048
      }
    }
  }

  # =========================================================================
  # External Data Collector - Economic calendar, FRED, commodities
  # =========================================================================
  group "external-data-collector" {
    count = 1

    network {
      mode = "host"
    }

    restart {
      attempts = 5
      delay    = "15s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "external-data-collector"

      check {
        name     = "external_collector_health"
        type     = "script"
        command  = "python3"
        args     = ["-c", "import sys; sys.exit(0)"]
        interval = "30s"
        timeout  = "10s"
      }
    }

    task "external-data-collector" {
      driver = "docker"

      config {
        image        = "suho-external-collector:latest"
        network_mode = "host"
      }

      template {
        data = <<-EOF
          # --- Service ---
          INSTANCE_ID=external-data-collector-1
          LOG_LEVEL=INFO
          PYTHONUNBUFFERED=1
          ECONOMIC_CALENDAR_HISTORY_MONTHS=1

          # --- NATS ---
          NATS_URL=nats://localhost:4222

          # --- PostgreSQL ---
          DB_HOST=localhost
          DB_PORT=5432
          DB_NAME=suho_trading
          DB_USER=suho_admin

          # --- Proxy (WARP via host networking) ---
          HTTP_PROXY=socks5://localhost:1080
          HTTPS_PROXY=socks5://localhost:1080
          NO_PROXY=localhost,127.0.0.1

          # --- Secrets ---
          {{ with nomadVar "nomad/jobs/databases" }}
          DB_PASSWORD={{ .postgres_password }}
          {{ end }}
          {{ with nomadVar "nomad/jobs/ingestion" }}
          POLYGON_API_KEY={{ .polygon_api_key }}
          ZAI_API_KEY={{ .zai_api_key }}
          FRED_API_KEY={{ .fred_api_key }}
          COINGECKO_API_KEY={{ .coingecko_api_key }}
          {{ end }}
        EOF

        destination = "secrets/external.env"
        env         = true

        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Wait for NATS + PostgreSQL + WARP
      template {
        data = <<-EOF
          {{- range service "nats" }}# NATS OK{{ end -}}
          {{- range service "postgresql" }}# PostgreSQL OK{{ end -}}
          {{- range service "warp" }}# WARP OK{{ end -}}
        EOF

        destination = "local/deps.txt"
        change_mode = "noop"

        wait {
          min = "5s"
          max = "60s"
        }
      }

      resources {
        cpu    = 300
        memory = 512
      }
    }
  }
}
