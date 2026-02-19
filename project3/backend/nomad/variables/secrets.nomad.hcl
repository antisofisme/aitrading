# =============================================================================
# SUHO Trading - Nomad Variables Template
# =============================================================================
#
# DO NOT COMMIT THIS FILE WITH REAL VALUES
# This is a template showing required secrets per job path.
#
# Deploy secrets using the Nomad CLI:
#
#   nomad var put nomad/jobs/databases \
#     postgres_password="CHANGE_ME" \
#     clickhouse_password="CHANGE_ME" \
#     dragonfly_password="CHANGE_ME" \
#     arango_password="CHANGE_ME" \
#     arango_jwt_secret="CHANGE_ME"
#
#   nomad var put nomad/jobs/ingestion \
#     polygon_api_key="CHANGE_ME" \
#     fred_api_key="" \
#     zai_api_key="" \
#     coingecko_api_key=""
#
#   nomad var put nomad/jobs/core \
#     jwt_secret="CHANGE_ME" \
#     jwt_expires_in="24h" \
#     jwt_issuer="suho-trading" \
#     jwt_audience="suho-api" \
#     telegram_bot_token=""
#
#   nomad var put nomad/jobs/warp \
#     warp_license_key="CHANGE_ME"
#
# =============================================================================
# Variable Paths and Required Keys:
# =============================================================================
#
# Path: nomad/jobs/databases
#   - postgres_password     (required) PostgreSQL/TimescaleDB password
#   - clickhouse_password   (required) ClickHouse password
#   - dragonfly_password    (required) DragonflyDB password
#   - arango_password       (required) ArangoDB root password
#   - arango_jwt_secret     (required) ArangoDB JWT secret
#
# Path: nomad/jobs/ingestion
#   - polygon_api_key       (required) Polygon.io API key
#   - fred_api_key          (optional) FRED economic data API key
#   - zai_api_key           (optional) ZAI API key
#   - coingecko_api_key     (optional) CoinGecko API key
#
# Path: nomad/jobs/core
#   - jwt_secret            (required) JWT signing secret for API Gateway
#   - jwt_expires_in        (required) JWT token expiry (e.g., "24h")
#   - jwt_issuer            (required) JWT issuer claim
#   - jwt_audience          (required) JWT audience claim
#   - telegram_bot_token    (optional) Telegram bot for notifications
#
# Path: nomad/jobs/warp
#   - warp_license_key      (optional) Cloudflare WARP license key
#
# =============================================================================
