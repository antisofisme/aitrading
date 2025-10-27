"""
Configuration loader for Dukascopy Historical Downloader
Centralized config via Central Hub (ConfigClient pattern)
"""
import os
import sys
import yaml
import logging
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass

# Add shared components to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..')))
from shared.components.config import ConfigClient

logger = logging.getLogger(__name__)


@dataclass
class PairConfig:
    """Trading pair configuration"""
    symbol: str  # Standard format: EUR/USD
    dukascopy_symbol: str  # Dukascopy format: EURUSD
    priority: int
    description: str = ""


class Config:
    """
    Configuration manager for Dukascopy downloader

    Centralized config via Central Hub (ConfigClient pattern)
    """

    def __init__(self, config_path: str = "/app/config/pairs.yaml"):
        self.config_path = config_path
        self._yaml_config = self._load_config()

        # Environment variables (SECRETS ONLY!)
        self.instance_id = os.getenv("INSTANCE_ID", "dukascopy-historical-1")
        self.log_level = os.getenv("LOG_LEVEL", "INFO")

        # ConfigClient for operational settings from Central Hub
        self._config_client: Optional[ConfigClient] = None
        self._operational_config: Dict = {}

        # Safe defaults (fallback if Central Hub unavailable)
        self._safe_defaults = self._default_config()

        # Load messaging configs from environment variables
        self._load_env_configs()

        logger.info("=" * 80)
        logger.info("DUKASCOPY HISTORICAL DOWNLOADER - CENTRALIZED CONFIG")
        logger.info("=" * 80)
        logger.info(f"Instance ID: {self.instance_id}")
        logger.info(f"Config Mode: Central Hub + Environment Variables")
        logger.info("=" * 80)

    def _load_env_configs(self):
        """Load NATS and Kafka configurations from environment variables"""
        logger.info("📡 Loading configuration from environment variables...")

        # NATS config - Use cluster by default (Central Hub v2.0 pattern)
        nats_url = os.getenv('NATS_URL', 'nats://nats-1:4222,nats://nats-2:4222,nats://nats-3:4222')
        if ',' in nats_url:
            # Cluster mode
            self._nats_cluster_urls = [url.strip() for url in nats_url.split(',')]
            logger.info(f"✅ NATS cluster: {len(self._nats_cluster_urls)} nodes")
        else:
            # Single server
            self._nats_cluster_urls = [nats_url]
            logger.info(f"✅ NATS single server: {nats_url}")

        # Kafka config
        kafka_brokers = os.getenv('KAFKA_BROKERS', 'suho-kafka:9092')
        self._kafka_brokers = [b.strip() for b in kafka_brokers.split(',')]
        logger.info(f"✅ Kafka brokers: {self._kafka_brokers}")

    async def init_async(self):
        """Initialize ConfigClient connection to Central Hub"""
        logger.info("📡 Initializing ConfigClient for dukascopy-historical-downloader...")

        self._config_client = ConfigClient(
            service_name="dukascopy-historical-downloader",
            safe_defaults=self._safe_defaults
        )

        try:
            await self._config_client.init_async()
            self._operational_config = await self._config_client.get_config()

            logger.info("✅ ConfigClient initialized successfully")
            logger.info(f"✅ Loaded config from Central Hub")
        except Exception as e:
            logger.warning(f"⚠️  Failed to connect to Central Hub: {e}")
            logger.warning(f"⚠️  Using safe defaults + YAML config")
            self._operational_config = self._safe_defaults

    def _default_config(self) -> Dict:
        """
        Safe defaults (Central Hub structure)

        Fallback configuration when Central Hub is unavailable
        """
        return {
            'operational': {
                'download': {
                    'max_concurrent': 5,
                    'rate_limit_per_sec': 5,
                    'retry_attempts': 3,
                    'chunk_months': 1
                },
                'aggregation': {
                    'enabled': True,
                    'timeframe': '1m'
                },
                'schedule': {
                    'mode': 'once',
                    'check_interval': 3600
                }
            }
        }

    def _load_config(self) -> Dict:
        """Load YAML configuration (fallback only)"""
        config_file = Path(self.config_path)

        # If config doesn't exist, return empty (not required anymore)
        if not config_file.exists():
            logger.warning(f"⚠️  YAML config not found: {self.config_path}")
            return {}

        with open(config_file, 'r') as f:
            return yaml.safe_load(f)

    @property
    def _config(self) -> Dict:
        """
        Merged configuration with priority:
        1. Operational config from Central Hub
        2. YAML config (fallback)
        """
        # Merge YAML into operational config (operational takes precedence)
        merged = dict(self._yaml_config)

        # Overlay operational config if available
        if self._operational_config:
            for key, value in self._operational_config.items():
                if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
                    merged[key].update(value)
                else:
                    merged[key] = value

        return merged

    @property
    def trading_pairs(self) -> List[PairConfig]:
        """Get trading pairs configuration"""
        pairs = []
        for pair in self._config.get('trading_pairs', []):
            pairs.append(PairConfig(
                symbol=pair['symbol'],
                dukascopy_symbol=pair['dukascopy_symbol'],
                priority=pair.get('priority', 5),
                description=pair.get('description', '')
            ))
        return pairs

    @property
    def download_config(self) -> Dict:
        """Get download configuration"""
        return self._config.get('download', {})

    @property
    def aggregation_config(self) -> Dict:
        """Get aggregation configuration"""
        return self._config.get('aggregation', {})

    @property
    def schedule_config(self) -> Dict:
        """Get schedule configuration"""
        return self._config.get('schedule', {})

    @property
    def nats_config(self) -> Dict:
        """
        Get NATS configuration from environment variables

        Returns:
            Dict with 'url' and connection parameters
        """
        if len(self._nats_cluster_urls) > 1:
            # Cluster mode
            return {
                'url': ','.join(self._nats_cluster_urls),
                'max_reconnect_attempts': -1,
                'reconnect_time_wait': 2,
                'ping_interval': 120
            }
        else:
            # Single server
            return {
                'url': self._nats_cluster_urls[0],
                'max_reconnect_attempts': -1,
                'reconnect_time_wait': 2,
                'ping_interval': 120
            }

    @property
    def kafka_config(self) -> Dict:
        """
        Get Kafka configuration from environment variables

        Returns:
            Dict with 'brokers' list
        """
        return {
            'brokers': self._kafka_brokers,
            'client_id': 'dukascopy-historical-downloader',
            'group_id': 'dukascopy-downloaders',
            'compression_type': 'lz4'
        }

    @property
    def clickhouse_config(self) -> Dict:
        """
        Get ClickHouse configuration (for gap detection)
        Uses historical_ticks table (ClickHouse tick table)
        """
        yaml_config = self._config.get('clickhouse_config', {})

        return {
            'host': os.getenv('CLICKHOUSE_HOST', yaml_config.get('host', 'suho-clickhouse')),
            'port': int(os.getenv('CLICKHOUSE_PORT', yaml_config.get('port', 9000))),
            'user': os.getenv('CLICKHOUSE_USER', yaml_config.get('user', 'suho_analytics')),
            'password': os.getenv('CLICKHOUSE_PASSWORD', yaml_config.get('password', '')),
            'database': yaml_config.get('database', 'suho_analytics'),
            'table': yaml_config.get('table', 'historical_ticks')  # ClickHouse historical ticks table
        }
