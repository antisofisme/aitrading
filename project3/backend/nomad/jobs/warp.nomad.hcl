# =============================================================================
# SUHO Trading - Cloudflare WARP Proxy
# SOCKS5 proxy for geo-restricted content (Dukascopy, ForexFactory)
# =============================================================================

job "warp" {
  datacenters = ["dc1"]
  type        = "service"

  group "warp" {
    count = 1

    network {
      mode = "host"
      port "socks5" { static = 1080 }
    }

    volume "warp_data" {
      type      = "host"
      source    = "warp_data"
      read_only = false
    }

    restart {
      attempts = 5
      delay    = "15s"
      interval = "5m"
      mode     = "delay"
    }

    service {
      name = "warp"
      port = "socks5"

      check {
        name     = "warp_socks5"
        type     = "script"
        command  = "curl"
        args     = ["--socks5-hostname", "127.0.0.1:1080", "-f", "-s", "https://cloudflare.com/cdn-cgi/trace"]
        interval = "30s"
        timeout  = "10s"
      }
    }

    task "warp" {
      driver = "docker"

      config {
        image      = "caomingjun/warp"
        ports      = ["socks5"]
        privileged = true

        sysctl = {
          "net.ipv6.conf.all.disable_ipv6"  = "0"
          "net.ipv4.conf.all.src_valid_mark" = "1"
        }
      }

      volume_mount {
        volume      = "warp_data"
        destination = "/var/lib/cloudflare-warp"
        read_only   = false
      }

      template {
        data = <<-EOF
          WARP_SLEEP=2
          {{ with nomadVar "nomad/jobs/warp" }}
          WARP_LICENSE_KEY={{ .warp_license_key }}
          {{ end }}
        EOF

        destination = "secrets/warp.env"
        env         = true
      }

      resources {
        cpu    = 300
        memory = 256
      }
    }
  }
}
