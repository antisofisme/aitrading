"""
Configuration loader for Data Bridge
Integrates with Central Hub for operational configs
"""
import os
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

# Import ConfigClient from shared components
# Note: /app/shared is already in sys.path (added in main.py)
try:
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

    def __init__(self, config_path: str = "/app/config/bridge.yaml"):
        self.config_path = config_path
        self._config = self._load_config()
        self._central_hub_config = {}
        self._config_client: Optional[ConfigClient] = None

        # Environment variables
        self.instance_id = os.getenv("INSTANCE_ID", "data-bridge-1")
        self.log_level = os.getenv("LOG_LEVEL", "INFO")

        # Load configs from environment variables
        self._load_env_configs()

    def _load_config(self) -> Dict:
        """Load YAML configuration with environment variable expansion"""
        config_file = Path(self.config_path)
        if not config_file.exists():
            logger.warning(f"Config file not found: {self.config_path}, using environment variables only")
            return {}

        with open(config_file, 'r') as f:
            content = f.read()
            # Expand environment variables in YAML
            content = self._expand_env_vars(content)
            return yaml.safe_load(content)

    def _expand_env_vars(self, content: str) -> str:
        """Expand ${VAR} environment variables in config"""
        import re
        pattern = r'\$\{([^}]+)\}'

        def replacer(match):
            var_name = match.group(1)
            return os.getenv(var_name, match.group(0))

        return re.sub(pattern, replacer, content)

    def _load_env_configs(self):
        """Load database and messaging configs from environment variables"""
        logger.info("📡 Loading configuration from environment variables...")

        # PostgreSQL config
        self._postgresql_config = {
            'connection': {
                'host': os.getenv('POSTGRES_HOST', 'localhost'),
                'port': int(os.getenv('POSTGRES_PORT', 5432)),
                'database': os.getenv('POSTGRES_DB', 'suho_trading'),
                'user': os.getenv('POSTGRES_USER', 'postgres'),
                'password': os.getenv('POSTGRES_PASSWORD', ''),
                'min_size': int(os.getenv('POSTGRES_MIN_POOL', 10)),
                'max_size': int(os.getenv('POSTGRES_MAX_POOL', 50))
            }
        }

        # DragonflyDB config
        self._dragonflydb_config = {
            'connection': {
                'host': os.getenv('DRAGONFLY_HOST', 'localhost'),
                'port': int(os.getenv('DRAGONFLY_PORT', 6379)),
                'password': os.getenv('DRAGONFLY_PASSWORD', ''),
                'db': int(os.getenv('DRAGONFLY_DB', 0))
            }
        }

        # ClickHouse config
        self._clickhouse_config = {
            'connection': {
                'host': os.getenv('CLICKHOUSE_HOST', 'localhost'),
                'port': int(os.getenv('CLICKHOUSE_PORT', 8123)),
                'http_port': int(os.getenv('CLICKHOUSE_HTTP_PORT', 8123)),
                'database': os.getenv('CLICKHOUSE_DATABASE', 'suho_analytics'),
                'user': os.getenv('CLICKHOUSE_USER', 'default'),
                'password': os.getenv('CLICKHOUSE_PASSWORD', '')
            }
        }

        # NATS config
        nats_url = os.getenv('NATS_URL', 'nats://localhost:4222')
        if ',' in nats_url:
            # Cluster mode
            self._nats_cluster_urls = [url.strip() for url in nats_url.split(',')]
            logger.info(f"✅ NATS cluster: {len(self._nats_cluster_urls)} nodes")
        else:
            # Single server
            self._nats_cluster_urls = [nats_url]
            logger.info(f"✅ NATS single server: {nats_url}")

        # Kafka config
        kafka_brokers = os.getenv('KAFKA_BROKERS', 'localhost:9092')
        self._kafka_brokers = [b.strip() for b in kafka_brokers.split(',')]
        logger.info(f"✅ Kafka brokers: {self._kafka_brokers}")

        logger.info(f"✅ PostgreSQL: {self._postgresql_config['connection']['host']}:{self._postgresql_config['connection']['port']}")
        logger.info(f"✅ DragonflyDB: {self._dragonflydb_config['connection']['host']}:{self._dragonflydb_config['connection']['port']}")
        logger.info(f"✅ ClickHouse: {self._clickhouse_config['connection']['host']}:{self._clickhouse_config['connection']['http_port']}")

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
                    "backpressure": {
                        "max_buffer_size": 50000,
                        "pause_threshold": 40000,
                        "resume_threshold": 20000
                    },
                    "monitoring": {
                        "report_interval_seconds": 300,
                        "enable_metrics": True
                    }
                }
            }

            # Initialize ConfigClient
            self._config_client = ConfigClient(
                service_name="data-bridge",
                safe_defaults=safe_defaults
            )
            await self._config_client.init_async()

            # Fetch config from Central Hub
            self._central_hub_config = await self._config_client.get_config()
            logger.info("✅ Loaded config from Central Hub")

        except Exception as e:
            logger.warning(f"⚠️  Failed to connect to Central Hub: {e}")
            logger.info("📋 Using local config as fallback")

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
    def nats_config(self) -> Dict[str, Any]:
        """
        Get NATS configuration

        Priority:
        1. Environment variables (NATS_URL)
        2. Central Hub (operational config)
        3. YAML config (subjects, reconnection params)
        """
        # Merge with Central Hub config if available
        hub_nats = self._get_merged_config('nats', {})

        # Get base params (with Central Hub priority)
        max_reconnect = hub_nats.get('max_reconnect_attempts',
                                     self._config.get('nats', {}).get('max_reconnect_attempts', -1))
        reconnect_wait = hub_nats.get('reconnect_time_wait',
                                      self._config.get('nats', {}).get('reconnect_time_wait', 2))
        ping_interval = hub_nats.get('ping_interval',
                                     self._config.get('nats', {}).get('ping_interval', 120))

        # Get subscriptions (Central Hub > YAML)
        subscriptions = hub_nats.get('subscriptions',
                                     self._config.get('nats', {}).get('subscriptions', []))

        # Get consumer settings (Central Hub > YAML)
        consumer = hub_nats.get('consumer',
                                self._config.get('nats', {}).get('consumer', {}))

        if len(self._nats_cluster_urls) > 1:
            # Cluster mode
            return {
                'cluster_urls': self._nats_cluster_urls,
                'url': ','.join(self._nats_cluster_urls),
                'max_reconnect_attempts': max_reconnect,
                'reconnect_time_wait': reconnect_wait,
                'ping_interval': ping_interval,
                'subscriptions': subscriptions,
                'consumer': consumer
            }
        else:
            # Single server
            return {
                'url': self._nats_cluster_urls[0],
                'max_reconnect_attempts': max_reconnect,
                'reconnect_time_wait': reconnect_wait,
                'ping_interval': ping_interval,
                'subscriptions': subscriptions,
                'consumer': consumer
            }

    @property
    def kafka_config(self) -> Dict[str, Any]:
        """
        Get Kafka configuration

        Priority:
        1. Environment variables (KAFKA_BROKERS)
        2. YAML config (topics, consumer params)
        """
        yaml_kafka = self._config.get('kafka', {})

        return {
            'brokers': self._kafka_brokers,
            'group_id': yaml_kafka.get('group_id', 'data-bridge'),
            'auto_offset_reset': yaml_kafka.get('auto_offset_reset', 'latest'),
            'enable_auto_commit': yaml_kafka.get('enable_auto_commit', True),
            'auto_commit_interval_ms': yaml_kafka.get('auto_commit_interval_ms', 5000),
            'fetch_min_bytes': yaml_kafka.get('fetch_min_bytes', 1024),
            'fetch_max_wait_ms': yaml_kafka.get('fetch_max_wait_ms', 500),
            'max_poll_records': yaml_kafka.get('max_poll_records', 500),
            'topics': yaml_kafka.get('topics', {})
        }

    @property
    def batch_config(self) -> Dict[str, Any]:
        """Get batch processing configuration"""
        return self._config.get('batch', {
            'tick_batch_size': 1000,
            'aggregate_batch_size': 500,
            'flush_interval_seconds': 5
        })

    @property
    def dedup_config(self) -> Dict[str, Any]:
        """Get deduplication configuration"""
        return self._config.get('deduplication', {
            'enabled': True,
            'cache_size': 10000,
            'cache_ttl_seconds': 3600
        })

    @property
    def monitoring_config(self) -> Dict[str, Any]:
        """Get monitoring configuration (from Central Hub or local)"""
        return self._get_merged_config('monitoring', self._config.get('monitoring', {
            'report_interval_seconds': 60,
            'enable_metrics': True
        }))

    @property
    def backpressure_config(self) -> Dict[str, Any]:
        """Get backpressure configuration (from Central Hub or local)"""
        return self._get_merged_config('backpressure', self._config.get('backpressure', {
            'max_buffer_size': 50000,
            'pause_threshold': 40000,
            'resume_threshold': 20000,
            'check_interval': 5
        }))

    @property
    def retry_queue_config(self) -> Dict[str, Any]:
        """Get retry queue configuration (from Central Hub or local)"""
        return self._get_merged_config('retry_queue', self._config.get('retry_queue', {
            'enabled': True,
            'max_retries': 3,
            'retry_delay': 5,
            'exponential_backoff': True,
            'max_retry_delay': 300
        }))

    @property
    def clickhouse_writer_config(self) -> Dict[str, Any]:
        """Get ClickHouse writer configuration (from Central Hub or local)"""
        return self._get_merged_config('clickhouse', self._config.get('clickhouse', {
            'batch_size': 5000,
            'flush_interval': 10,
            'max_buffer_size': 20000,
            'retry_enabled': True,
            'retry_attempts': 3
        }))

    @property
    def timescaledb_writer_config(self) -> Dict[str, Any]:
        """Get TimescaleDB writer configuration (from Central Hub or local)"""
        return self._get_merged_config('timescaledb', self._config.get('timescaledb', {
            'batch_size': 1000,
            'flush_interval': 5,
            'max_buffer_size': 10000
        }))

    @property
    def external_data_config(self) -> Dict[str, Any]:
        """Get external data configuration (from Central Hub or local)"""
        return self._get_merged_config('external_data', self._config.get('external_data', {
            'enabled': True,
            'batch_size': 1000,
            'flush_interval': 10
        }))

    @property
    def scaling_config(self) -> Dict[str, Any]:
        """Get scaling configuration (from Central Hub or local)"""
        return self._get_merged_config('scaling', self._config.get('scaling', {
            'instance_number': 1,
            'total_instances': 3,
            'distribution_strategy': 'modulo'
        }))

    @property
    def database_configs(self) -> Dict[str, Any]:
        """
        Get database configurations from environment variables

        Returns database configs in format expected by DatabasePoolManager:
        {'postgresql': {...}, 'dragonflydb': {...}, 'clickhouse': {...}}

        Note: DatabasePoolManager will map these to internal names:
        - postgresql -> timescale
        - dragonflydb -> dragonfly
        """
        return {
            'postgresql': self._postgresql_config,
            'dragonflydb': self._dragonflydb_config,
            'clickhouse': self._clickhouse_config
        }
