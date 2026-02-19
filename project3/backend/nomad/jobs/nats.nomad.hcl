# =============================================================================
# SUHO Trading - NATS Messaging (Single Node + JetStream)
# Simplified from 3-node cluster for single VPS deployment
# =============================================================================

job "nats" {
  datacenters = ["dc1"]
  type        = "service"

  group "nats" {
    count = 1

    network {
      mode = "host"
      port "client"  { static = 4222 }
      port "monitor" { static = 8222 }
    }

    volume "nats_data" {
      type      = "host"
      source    = "nats_data"
      read_only = false
    }

    restart {
      attempts = 5
      delay    = "10s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "nats"
      port = "client"

      check {
        name     = "nats_healthz"
        type     = "http"
        port     = "monitor"
        path     = "/healthz"
        interval = "10s"
        timeout  = "5s"
      }
    }

    # Monitoring endpoint registered separately
    service {
      name = "nats-monitor"
      port = "monitor"
    }

    task "nats" {
      driver = "docker"

      config {
        image = "nats:2.10-alpine"
        ports = ["client", "monitor"]

        args = [
          "--name=suho-nats",
          "--jetstream",
          "--store_dir=/data",
          "--http_port=8222",
        ]
      }

      volume_mount {
        volume      = "nats_data"
        destination = "/data"
        read_only   = false
      }

      resources {
        cpu    = 500
        memory = 512
      }
    }
  }
}
