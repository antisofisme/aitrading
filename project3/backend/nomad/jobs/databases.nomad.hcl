# =============================================================================
# SUHO Trading - Database Infrastructure
# PostgreSQL (TimescaleDB), ClickHouse, DragonflyDB, Weaviate, ArangoDB
# =============================================================================

job "databases" {
  datacenters = ["dc1"]
  type        = "service"

  # =========================================================================
  # PostgreSQL with TimescaleDB
  # =========================================================================
  group "postgresql" {
    count = 1

    network {
      mode = "host"
      port "pg" { static = 5432 }
    }

    volume "postgresql_data" {
      type      = "host"
      source    = "postgresql_data"
      read_only = false
    }

    volume "pg_init_scripts" {
      type      = "host"
      source    = "pg_init_scripts"
      read_only = true
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "postgresql"
      port = "pg"

      check {
        name     = "pg_isready"
        type     = "script"
        command  = "pg_isready"
        args     = ["-U", "suho_admin", "-d", "suho_trading"]
        interval = "10s"
        timeout  = "5s"
      }
    }

    task "postgresql" {
      driver = "docker"

      config {
        image = "timescale/timescaledb-ha:pg16"

        ports = ["pg"]

        args = [
          "postgres",
          "-c", "shared_preload_libraries=timescaledb",
          "-c", "max_connections=200",
          "-c", "shared_buffers=512MB",
          "-c", "effective_cache_size=1GB",
        ]

        volumes = [
          "secrets/pg-init:/docker-entrypoint-initdb.d",
        ]
      }

      volume_mount {
        volume      = "postgresql_data"
        destination = "/home/postgres/pgdata/data"
        read_only   = false
      }

      volume_mount {
        volume      = "pg_init_scripts"
        destination = "/docker-entrypoint-initdb.d"
        read_only   = true
      }

      template {
        data = <<-EOF
          POSTGRES_DB=suho_trading
          POSTGRES_USER=suho_admin
          {{ with nomadVar "nomad/jobs/databases" }}
          POSTGRES_PASSWORD={{ .postgres_password }}
          {{ end }}
          POSTGRES_MULTIPLE_DATABASES=suho_trading,suho_analytics
          TS_TUNE_MEMORY=4GB
          TS_TUNE_NUM_CPUS=4
        EOF

        destination = "secrets/db.env"
        env         = true
      }

      resources {
        cpu    = 2000
        memory = 2048
      }
    }
  }

  # =========================================================================
  # ClickHouse - OLAP Analytics
  # =========================================================================
  group "clickhouse" {
    count = 1

    network {
      mode = "host"
      port "http"   { static = 8123 }
      port "native" { static = 9000 }
    }

    volume "clickhouse_data" {
      type      = "host"
      source    = "clickhouse_data"
      read_only = false
    }

    volume "clickhouse_logs" {
      type      = "host"
      source    = "clickhouse_logs"
      read_only = false
    }

    volume "ch_init_scripts" {
      type      = "host"
      source    = "ch_init_scripts"
      read_only = true
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "clickhouse"
      port = "http"

      check {
        name     = "clickhouse_select_1"
        type     = "script"
        command  = "clickhouse-client"
        args     = ["--query", "SELECT 1"]
        interval = "10s"
        timeout  = "5s"
      }
    }

    task "clickhouse" {
      driver = "docker"

      config {
        image = "clickhouse/clickhouse-server:24.8"
        ports = ["http", "native"]

        ulimit {
          nofile = "262144:262144"
        }
      }

      volume_mount {
        volume      = "clickhouse_data"
        destination = "/var/lib/clickhouse"
        read_only   = false
      }

      volume_mount {
        volume      = "clickhouse_logs"
        destination = "/var/log/clickhouse-server"
        read_only   = false
      }

      volume_mount {
        volume      = "ch_init_scripts"
        destination = "/docker-entrypoint-initdb.d"
        read_only   = true
      }

      template {
        data = <<-EOF
          CLICKHOUSE_DB=suho_analytics
          CLICKHOUSE_USER=suho_analytics
          {{ with nomadVar "nomad/jobs/databases" }}
          CLICKHOUSE_PASSWORD={{ .clickhouse_password }}
          {{ end }}
          CLICKHOUSE_DEFAULT_ACCESS_MANAGEMENT=1
        EOF

        destination = "secrets/ch.env"
        env         = true
      }

      resources {
        cpu    = 2000
        memory = 2048
      }
    }
  }

  # =========================================================================
  # DragonflyDB - High-performance Redis Cache
  # =========================================================================
  group "dragonflydb" {
    count = 1

    network {
      mode = "host"
      port "redis" { static = 6379 }
    }

    volume "dragonflydb_data" {
      type      = "host"
      source    = "dragonflydb_data"
      read_only = false
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "dragonflydb"
      port = "redis"

      check {
        name     = "redis_ping"
        type     = "script"
        command  = "redis-cli"
        args     = ["-a", "${DRAGONFLY_PASSWORD}", "ping"]
        interval = "10s"
        timeout  = "5s"
      }
    }

    task "dragonflydb" {
      driver = "docker"

      config {
        image = "docker.dragonflydb.io/dragonflydb/dragonfly:v1.21.2"
        ports = ["redis"]

        args = [
          "dragonfly",
          "--logtostderr",
          "--requirepass=${DRAGONFLY_PASSWORD}",
        ]
      }

      volume_mount {
        volume      = "dragonflydb_data"
        destination = "/data"
        read_only   = false
      }

      template {
        data = <<-EOF
          {{ with nomadVar "nomad/jobs/databases" }}
          DRAGONFLY_PASSWORD={{ .dragonfly_password }}
          {{ end }}
        EOF

        destination = "secrets/dragonfly.env"
        env         = true
      }

      resources {
        cpu    = 1000
        memory = 1024
      }
    }
  }

  # =========================================================================
  # Weaviate - Vector Database for AI/ML
  # =========================================================================
  group "weaviate" {
    count = 1

    network {
      mode = "host"
      port "http" { static = 8080 }
      port "grpc" { static = 50051 }
    }

    volume "weaviate_data" {
      type      = "host"
      source    = "weaviate_data"
      read_only = false
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "weaviate"
      port = "http"

      check {
        name     = "weaviate_ready"
        type     = "http"
        path     = "/v1/.well-known/ready"
        interval = "15s"
        timeout  = "5s"
      }
    }

    task "weaviate" {
      driver = "docker"

      config {
        image = "cr.weaviate.io/semitechnologies/weaviate:1.26.1"
        ports = ["http", "grpc"]
      }

      volume_mount {
        volume      = "weaviate_data"
        destination = "/var/lib/weaviate"
        read_only   = false
      }

      env {
        QUERY_DEFAULTS_LIMIT                    = "25"
        AUTHENTICATION_ANONYMOUS_ACCESS_ENABLED = "true"
        PERSISTENCE_DATA_PATH                   = "/var/lib/weaviate"
        DEFAULT_VECTORIZER_MODULE               = "none"
        ENABLE_MODULES                          = ""
        CLUSTER_HOSTNAME                        = "weaviate-node1"
        LOG_LEVEL                               = "info"
      }

      resources {
        cpu    = 1000
        memory = 1024
      }
    }
  }

  # =========================================================================
  # ArangoDB - Multi-model Graph Database
  # =========================================================================
  group "arangodb" {
    count = 1

    network {
      mode = "host"
      port "http" { static = 8529 }
    }

    volume "arangodb_data" {
      type      = "host"
      source    = "arangodb_data"
      read_only = false
    }

    volume "arangodb_apps" {
      type      = "host"
      source    = "arangodb_apps"
      read_only = false
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "arangodb"
      port = "http"

      check {
        name     = "arangodb_version"
        type     = "http"
        path     = "/_api/version"
        interval = "15s"
        timeout  = "5s"
      }
    }

    task "arangodb" {
      driver = "docker"

      config {
        image = "arangodb:3.12.1"
        ports = ["http"]

        args = [
          "arangod",
          "--server.endpoint=tcp://0.0.0.0:8529",
          "--database.directory=/var/lib/arangodb3",
          "--log.level=info",
          "--server.authentication=true",
          "--server.jwt-secret=${ARANGO_JWT_SECRET}",
        ]
      }

      volume_mount {
        volume      = "arangodb_data"
        destination = "/var/lib/arangodb3"
        read_only   = false
      }

      volume_mount {
        volume      = "arangodb_apps"
        destination = "/var/lib/arangodb3-apps"
        read_only   = false
      }

      template {
        data = <<-EOF
          ARANGO_NO_AUTH=0
          {{ with nomadVar "nomad/jobs/databases" }}
          ARANGO_ROOT_PASSWORD={{ .arango_password }}
          ARANGO_JWT_SECRET={{ .arango_jwt_secret }}
          {{ end }}
        EOF

        destination = "secrets/arango.env"
        env         = true
      }

      resources {
        cpu    = 1000
        memory = 1024
      }
    }
  }
}
