"""
Configuration loader for Polygon.io Live Collector
Centralized config via Central Hub (ConfigClient pattern)
"""
import os
import yaml
import sys
import asyncio
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

# Add shared components to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..')))
from shared.components.config import ConfigClient

logger = logging.getLogger(__name__)

@dataclass
class PairConfig:
    symbol: str
    polygon_symbol: str
    description: str
    priority: int
    use_case: str = None
    volatility: str = None
    poll_interval: int = None

class Config:
    def __init__(self, config_path: str = "/app/config/pairs.yaml"):
        self.config_path = config_path

        # Environment variables (SECRETS ONLY!)
        self.polygon_api_key = os.getenv("POLYGON_API_KEY")
        if not self.polygon_api_key:
            raise ValueError("POLYGON_API_KEY environment variable not set")

        self.instance_id = os.getenv("INSTANCE_ID", "polygon-live-collector-1")
        self.log_level = os.getenv("LOG_LEVEL", "INFO")

        # ConfigClient for operational settings from Central Hub
        self._config_client: Optional[ConfigClient] = None
        self._operational_config: Dict = {}

        # Safe defaults (fallback if Central Hub unavailable)
        self._safe_defaults = self._default_config()

        # Legacy YAML config (fallback only)
        self._yaml_config = self._load_yaml_config()

        # Load messaging configs from environment variables
        self._load_env_configs()

        logger.info("=" * 80)
        logger.info("POLYGON LIVE COLLECTOR - CENTRALIZED CONFIG")
        logger.info("=" * 80)
        logger.info(f"Instance ID: {self.instance_id}")
        logger.info(f"Config Mode: Central Hub + Environment Variables")
        logger.info("=" * 80)

    def _load_env_configs(self):
        """Load NATS and Kafka configs from environment variables"""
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
        logger.info("📡 Initializing ConfigClient for polygon-live-collector...")

        self._config_client = ConfigClient(
            service_name="polygon-live-collector",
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
                'websocket': {
                    'enabled': True,
                    'subscription_prefix': 'CA',
                    'reconnect_attempts': 5,
                    'reconnect_delay': 2
                },
                'rest': {
                    'enabled': True,
                    'poll_interval': 180,
                    'timeout': 30
                },
                'aggregates': {
                    'enabled': False,
                    'subscription_prefix': 'CAS'
                },
                'monitoring': {
                    'enabled': True,
                    'interval': 60
                }
            }
        }

    def _load_yaml_config(self) -> Dict:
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
    def websocket_trading_pairs(self) -> List[PairConfig]:
        """Get WebSocket trading pairs"""
        pairs = []
        for pair in self._config.get('websocket_trading_pairs', []):
            pairs.append(PairConfig(
                symbol=pair['symbol'],
                polygon_symbol=pair['polygon_symbol'],
                description=pair['description'],
                priority=pair['priority'],
                volatility=pair.get('volatility')
            ))
        return pairs

    @property
    def websocket_analysis_pairs(self) -> List[PairConfig]:
        """Get WebSocket analysis pairs"""
        pairs = []
        for pair in self._config.get('websocket_analysis_pairs', []):
            pairs.append(PairConfig(
                symbol=pair['symbol'],
                polygon_symbol=pair['polygon_symbol'],
                description=pair['description'],
                priority=pair['priority'],
                use_case=pair.get('use_case')
            ))
        return pairs

    @property
    def rest_confirmation_pairs(self) -> List[PairConfig]:
        """Get REST confirmation pairs"""
        pairs = []
        for pair in self._config.get('rest_confirmation_pairs', []):
            pairs.append(PairConfig(
                symbol=pair['symbol'],
                polygon_symbol=pair['polygon_symbol'],
                description=pair['description'],
                priority=pair.get('priority', 5),
                use_case=pair.get('use_case'),
                poll_interval=pair.get('poll_interval', 180)
            ))
        return pairs

    @property
    def all_websocket_pairs(self) -> List[PairConfig]:
        """Get all WebSocket pairs (trading + analysis)"""
        return self.websocket_trading_pairs + self.websocket_analysis_pairs

    @property
    def websocket_config(self) -> Dict:
        """Get WebSocket configuration"""
        return self._config.get('websocket_config', {})

    @property
    def rest_config(self) -> Dict:
        """Get REST API configuration"""
        return self._config.get('rest_config', {})

    @property
    def nats_config(self) -> Dict:
        """
        Get NATS configuration from environment variables

        Priority: 1. Environment variables, 2. YAML config
        """
        yaml_nats = self._config.get('nats_config', {})

        if len(self._nats_cluster_urls) > 1:
            # Cluster mode
            return {
                'url': ','.join(self._nats_cluster_urls),
                'max_reconnect_attempts': yaml_nats.get('max_reconnect_attempts', -1),
                'reconnect_time_wait': yaml_nats.get('reconnect_time_wait', 2)
            }
        else:
            # Single server
            return {
                'url': self._nats_cluster_urls[0],
                'max_reconnect_attempts': yaml_nats.get('max_reconnect_attempts', -1),
                'reconnect_time_wait': yaml_nats.get('reconnect_time_wait', 2)
            }

    @property
    def kafka_config(self) -> Dict:
        """
        Get Kafka configuration from environment variables

        Priority: 1. Environment variables, 2. YAML config
        """
        yaml_kafka = self._config.get('kafka_config', {})

        return {
            'brokers': self._kafka_brokers,
            'client_id': yaml_kafka.get('client_id', 'polygon-live-collector'),
            'group_id': yaml_kafka.get('group_id', 'polygon-collectors')
        }

    @property
    def monitoring_config(self) -> Dict:
        """Get monitoring configuration"""
        return self._config.get('monitoring', {})

    def get_websocket_subscriptions(self) -> List[str]:
        """
        Generate WebSocket subscription list
        Format: CA.C:EURUSD (Quotes for EUR/USD)
        """
        subscriptions = []
        prefix = self.websocket_config.get('subscription_prefix', 'CA')

        for pair in self.all_websocket_pairs:
            # Polygon uses format: CA.C:EURUSD
            subscription = f"{prefix}.{pair.polygon_symbol}"
            subscriptions.append(subscription)

        return subscriptions

    @property
    def aggregate_config(self) -> Dict:
        """Get aggregate configuration"""
        return self._config.get('aggregate_config', {})

    def get_aggregate_subscriptions(self) -> List[str]:
        """
        Generate aggregate WebSocket subscription list
        Format: CAS.C:EURUSD (Aggregates per second for EUR/USD)
        """
        agg_config = self.aggregate_config

        if not agg_config.get('enabled', False):
            return []

        subscriptions = []
        prefix = agg_config.get('websocket', {}).get('subscription_prefix', 'CAS')
        pairs = agg_config.get('websocket', {}).get('pairs', [])

        for pair_symbol in pairs:
            # Polygon uses format: CAS.C:EURUSD
            subscription = f"{prefix}.{pair_symbol}"
            subscriptions.append(subscription)

        return subscriptions
