"""
Configuration loader for Tick Aggregator
Integrates with Central Hub for operational configs
"""
import os
import yaml
import asyncio
from pathlib import Path
from typing import Dict, Any, Optional, List
import logging

logger = logging.getLogger(__name__)

# Import ConfigClient from shared components
try:
    import sys
    sys.path.insert(0, '/app/shared')
    from components.config import ConfigClient
    CONFIG_CLIENT_AVAILABLE = True
except ImportError:
    logger.warning("⚠️  ConfigClient not available, using local config only")
    CONFIG_CLIENT_AVAILABLE = False


class Config:
    """
    Configuration Manager with Central Hub Integration

    Config Priority:
    1. Central Hub (operational configs from PostgreSQL)
    2. Local YAML file (fallback + static configs)
    3. Safe defaults

    This allows:
    - Hot-reload via Central Hub API
    - Disaster recovery via local YAML
    - Zero-downtime config updates
    """

    def __init__(self, config_path: str = "/app/config/aggregator.yaml"):
        self.config_path = config_path
        self._config = self._load_local_config()
        self._central_hub_config = {}
        self._config_client: Optional[ConfigClient] = None

        # Environment variables
        self.instance_id = os.getenv("INSTANCE_ID", "aggregator-1")
        self.log_level = os.getenv("LOG_LEVEL", "INFO")

        # Load database and messaging configs from environment variables
        self._load_env_configs()

    def _load_local_config(self) -> Dict:
        """Load local YAML configuration (fallback)"""
        config_file = Path(self.config_path)
        if not config_file.exists():
            logger.warning(f"⚠️  Local config file not found: {self.config_path}, using defaults")
            return {}

        try:
            with open(config_file, 'r') as f:
                content = f.read()
                # Expand environment variables in YAML
                content = self._expand_env_vars(content)
                config = yaml.safe_load(content)
                logger.info(f"✅ Loaded local config from {self.config_path}")
                return config
        except Exception as e:
            logger.error(f"❌ Failed to load local config: {e}")
            return {}

    def _expand_env_vars(self, content: str) -> str:
        """Expand ${VAR} environment variables in config"""
        import re
        pattern = r'\$\{([^}]+)\}'

        def replacer(match):
            var_name = match.group(1)
            return os.getenv(var_name, match.group(0))

        return re.sub(pattern, replacer, content)

    async def init_async(self):
        """
        Initialize Central Hub ConfigClient (async)
        Call this after creating Config object
        """
        if not CONFIG_CLIENT_AVAILABLE:
            logger.warning("⚠️  Central Hub integration disabled (ConfigClient not available)")
            return

        try:
            # Safe defaults (used when Central Hub unavailable)
            safe_defaults = {
                "operational": {
                    "aggregation": {
                        "batch_size": 10000,
                        "max_symbols_per_batch": 10
                    },
                    "monitoring": {
                        "report_interval_seconds": 300,
                        "enable_metrics": True
                    }
                }
            }

            # Initialize ConfigClient
            self._config_client = ConfigClient(
                service_name="tick-aggregator",
                safe_defaults=safe_defaults
            )
            await self._config_client.init_async()

            # Fetch config from Central Hub
            self._central_hub_config = await self._config_client.get_config()
            logger.info("✅ Loaded config from Central Hub")

        except Exception as e:
            logger.warning(f"⚠️  Failed to connect to Central Hub: {e}")
            logger.info("📋 Using local config as fallback")

    def _load_env_configs(self):
        """Load database and messaging configs from environment variables"""
        # PostgreSQL/TimescaleDB config
        self._postgresql_config = {
            'host': os.getenv('POSTGRES_HOST', 'localhost'),
            'port': int(os.getenv('POSTGRES_PORT', '5432')),
            'database': os.getenv('POSTGRES_DB', 'suho_trading'),
            'user': os.getenv('POSTGRES_USER', 'admin'),
            'password': os.getenv('POSTGRES_PASSWORD', ''),
            'pool_size': int(os.getenv('POSTGRES_POOL_SIZE', '5')),
            'tenant_id': os.getenv('TENANT_ID', 'system')
        }

        # ClickHouse config
        self._clickhouse_config = {
            'host': os.getenv('CLICKHOUSE_HOST', 'localhost'),
            'port': int(os.getenv('CLICKHOUSE_PORT', '9000')),
            'database': os.getenv('CLICKHOUSE_DATABASE', 'suho_analytics'),
            'user': os.getenv('CLICKHOUSE_USER', 'suho_analytics'),
            'password': os.getenv('CLICKHOUSE_PASSWORD', '')
        }

        # NATS config (cluster support)
        nats_urls = os.getenv('NATS_URL', 'nats://localhost:4222')
        cluster_urls = [url.strip() for url in nats_urls.split(',')]

        self._nats_config = {
            'cluster_urls': cluster_urls,
            'url': nats_urls,
            'max_reconnect_attempts': int(os.getenv('NATS_MAX_RECONNECT_ATTEMPTS', '-1')),
            'reconnect_time_wait': int(os.getenv('NATS_RECONNECT_TIME_WAIT', '2')),
            'ping_interval': int(os.getenv('NATS_PING_INTERVAL', '120')),
        }

        # Kafka config
        kafka_brokers = os.getenv('KAFKA_BROKERS', 'localhost:9092')
        self._kafka_config = {
            'brokers': [broker.strip() for broker in kafka_brokers.split(',')],
            'compression_type': os.getenv('KAFKA_COMPRESSION_TYPE', 'lz4')
        }

        logger.info("✅ Loaded configs from environment variables (PostgreSQL, ClickHouse, NATS, Kafka)")

    def _get_merged_config(self, key: str, default: Any = None) -> Any:
        """
        Get config value with priority:
        1. Central Hub config (if available)
        2. Local YAML config
        3. Default value
        """
        # Try Central Hub first
        if self._central_hub_config:
            operational = self._central_hub_config.get('operational', {})
            if key in operational:
                return operational[key]

        # Fallback to local YAML
        if key in self._config:
            return self._config[key]

        return default

    @property
    def database_config(self) -> Dict[str, Any]:
        """Get database configuration (TimescaleDB)"""
        return self._postgresql_config

    @property
    def nats_config(self) -> Dict[str, Any]:
        """Get NATS configuration with cluster support"""
        # Merge with Central Hub config if available
        hub_nats = self._get_merged_config('nats', {})
        if hub_nats:
            # Use Central Hub subjects if available
            self._nats_config['subjects'] = hub_nats.get('subjects', {})
        else:
            # Fallback to local config
            self._nats_config['subjects'] = self._config.get('nats', {}).get('subjects', {})

        return self._nats_config

    @property
    def kafka_config(self) -> Dict[str, Any]:
        """Get Kafka configuration"""
        # Merge with Central Hub config
        hub_kafka = self._get_merged_config('kafka', {})
        if hub_kafka:
            self._kafka_config['topics'] = hub_kafka.get('topics', {})
        else:
            self._kafka_config['topics'] = self._config.get('kafka', {}).get('topics', {})

        return self._kafka_config

    @property
    def aggregation_config(self) -> Dict[str, Any]:
        """Get aggregation configuration (from Central Hub or local)"""
        return self._get_merged_config('aggregation', self._config.get('aggregation', {}))

    @property
    def timeframes(self) -> List[Dict[str, Any]]:
        """Get timeframe configurations"""
        agg_config = self.aggregation_config
        return agg_config.get('timeframes', [])

    @property
    def symbols(self) -> List[str]:
        """Get symbols to process"""
        return self._get_merged_config('symbols', [
            "EURUSD", "GBPUSD", "USDJPY", "AUDUSD",
            "USDCAD", "NZDUSD", "USDCHF", "EURGBP",
            "EURJPY", "GBPJPY", "AUDJPY", "NZDJPY",
            "XAUUSD", "XAGUSD"
        ])

    @property
    def monitoring_config(self) -> Dict[str, Any]:
        """Get monitoring configuration"""
        return self._get_merged_config('monitoring', self._config.get('monitoring', {}))

    @property
    def state_config(self) -> Dict[str, Any]:
        """Get state management configuration"""
        return self._get_merged_config('state', self._config.get('state', {}))

    @property
    def clickhouse_config(self) -> Dict[str, Any]:
        """Get ClickHouse configuration for gap detection"""
        return self._clickhouse_config

    @property
    def processors_config(self) -> Dict[str, Any]:
        """Get processor schedules (for 4-component architecture)"""
        return self._get_merged_config('processors', {})
