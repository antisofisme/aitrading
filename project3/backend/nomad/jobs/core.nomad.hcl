# =============================================================================
# SUHO Trading - Core Services
# Central Hub (configuration manager) + API Gateway (entry point)
# =============================================================================

job "core" {
  datacenters = ["dc1"]
  type        = "service"

  # =========================================================================
  # Central Hub - Configuration and Component Management
  # =========================================================================
  group "central-hub" {
    count = 1

    network {
      mode = "host"
      port "http" { static = 7000 }
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "central-hub"
      port = "http"

      check {
        name     = "central_hub_health"
        type     = "http"
        path     = "/health"
        interval = "10s"
        timeout  = "5s"
      }
    }

    # Wait for dependencies to be healthy in Consul
    task "central-hub" {
      driver = "docker"

      config {
        image        = "suho-central-hub:latest"
        ports        = ["http"]
        network_mode = "host"
      }

      # Dependency resolution via Consul template
      # Blocks task start until services are registered and healthy
      template {
        data = <<-EOF
          # --- Service Discovery (host networking = localhost) ---
          POSTGRES_HOST=localhost
          POSTGRES_PORT=5432
          POSTGRES_DB=suho_trading
          POSTGRES_USER=suho_admin

          DRAGONFLY_HOST=localhost
          DRAGONFLY_PORT=6379

          CLICKHOUSE_HOST=localhost
          CLICKHOUSE_PORT=8123
          CLICKHOUSE_DB=suho_analytics
          CLICKHOUSE_USER=suho_analytics

          NATS_URL=nats://localhost:4222
          NATS_CLUSTER_URLS=nats://localhost:4222
          NATS_HOST=localhost
          NATS_PORT=4222

          # --- Secrets from Nomad Variables ---
          {{ with nomadVar "nomad/jobs/databases" }}
          POSTGRES_PASSWORD={{ .postgres_password }}
          CLICKHOUSE_PASSWORD={{ .clickhouse_password }}
          DRAGONFLY_PASSWORD={{ .dragonfly_password }}
          ARANGO_ROOT_PASSWORD={{ .arango_password }}
          ARANGO_JWT_SECRET={{ .arango_jwt_secret }}
          {{ end }}

          # --- Service Settings ---
          NODE_ENV=production
          PYTHONPATH=/app
          DATABASE_URL=postgresql://suho_admin:{{ with nomadVar "nomad/jobs/databases" }}{{ .postgres_password }}{{ end }}@localhost:5432/suho_trading
          CACHE_URL=redis://:{{ with nomadVar "nomad/jobs/databases" }}{{ .dragonfly_password }}{{ end }}@localhost:6379/0
          HOT_RELOAD_ENABLED=false
          COMPONENT_WATCH_ENABLED=false
          DISABLE_AUTH=false
        EOF

        destination = "secrets/central-hub.env"
        env         = true

        # Wait for Consul services to be healthy
        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Consul template to verify dependencies are up
      template {
        data = <<-EOF
          {{- range service "postgresql" }}# PostgreSQL OK: {{ .Address }}:{{ .Port }}
          {{ end -}}
          {{- range service "dragonflydb" }}# DragonflyDB OK: {{ .Address }}:{{ .Port }}
          {{ end -}}
          {{- range service "nats" }}# NATS OK: {{ .Address }}:{{ .Port }}
          {{ end -}}
        EOF

        destination = "local/deps-check.txt"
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
  # API Gateway - Main Entry Point
  # =========================================================================
  group "api-gateway" {
    count = 1

    network {
      mode = "host"
      port "http"     { static = 8000 }
      port "ws_trade" { static = 8001 }
      port "ws_price" { static = 8002 }
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "api-gateway"
      port = "http"

      check {
        name     = "api_gateway_health"
        type     = "http"
        path     = "/health"
        interval = "15s"
        timeout  = "5s"
      }
    }

    task "api-gateway" {
      driver = "docker"

      config {
        image        = "suho-api-gateway:latest"
        ports        = ["http", "ws_trade", "ws_price"]
        network_mode = "host"
      }

      template {
        data = <<-EOF
          # --- Service Discovery ---
          POSTGRES_HOST=localhost
          POSTGRES_PORT=5432
          POSTGRES_DB=suho_trading
          POSTGRES_USER=suho_admin
          NATS_URL=nats://localhost:4222
          CENTRAL_HUB_URL=http://localhost:7000

          # --- Secrets ---
          {{ with nomadVar "nomad/jobs/databases" }}
          POSTGRES_PASSWORD={{ .postgres_password }}
          DRAGONFLY_PASSWORD={{ .dragonfly_password }}
          {{ end }}
          {{ with nomadVar "nomad/jobs/core" }}
          JWT_SECRET={{ .jwt_secret }}
          JWT_EXPIRES_IN={{ .jwt_expires_in }}
          JWT_ISSUER={{ .jwt_issuer }}
          JWT_AUDIENCE={{ .jwt_audience }}
          TELEGRAM_BOT_TOKEN={{ .telegram_bot_token }}
          {{ end }}

          # --- App Config ---
          NODE_ENV=production
          PORT=8000
          DATABASE_URL=postgresql://suho_admin:{{ with nomadVar "nomad/jobs/databases" }}{{ .postgres_password }}{{ end }}@localhost:5432/suho_trading
          CACHE_URL=redis://:{{ with nomadVar "nomad/jobs/databases" }}{{ .dragonfly_password }}{{ end }}@localhost:6379/0
          LOG_LEVEL=info
          HOT_RELOAD_ENABLED=false
          CORS_ENABLED=true
          WEBSOCKET_ENABLED=true
        EOF

        destination = "secrets/api-gateway.env"
        env         = true

        wait {
          min = "5s"
          max = "30s"
        }
      }

      # Dependency check: wait for central-hub + databases
      template {
        data = <<-EOF
          {{- range service "postgresql" }}# PostgreSQL OK
          {{ end -}}
          {{- range service "dragonflydb" }}# DragonflyDB OK
          {{ end -}}
          {{- range service "nats" }}# NATS OK
          {{ end -}}
          {{- range service "central-hub" }}# Central Hub OK
          {{ end -}}
        EOF

        destination = "local/deps-check.txt"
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
}
