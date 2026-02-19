"""
NATS Publisher for External Data
Supports multiple data types with flexible topic routing

Migrated from dual NATS+Kafka to NATS-only.
JetStream external_data_stream replaces Kafka for market.external.* archival.
"""
import asyncio
import json
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from nats.aio.client import Client as NATS
from enum import Enum

logger = logging.getLogger(__name__)


class DataType(Enum):
    """Supported external data types"""
    ECONOMIC_CALENDAR = "economic_calendar"
    NEWS = "news"
    SENTIMENT = "sentiment"
    COT_REPORT = "cot_report"
    MARKET_CONTEXT = "market_context"
    ALTERNATIVE_DATA = "alternative_data"

    # Active data types (implemented)
    FRED_ECONOMIC = "fred_economic"              # FRED economic indicators
    CRYPTO_SENTIMENT = "crypto_sentiment"        # CoinGecko crypto sentiment
    FEAR_GREED_INDEX = "fear_greed_index"        # Crypto fear & greed index
    COMMODITY_PRICES = "commodity_prices"        # Yahoo Finance commodities
    MARKET_SESSIONS = "market_sessions"          # Forex market sessions

    # Future data types
    CENTRAL_BANK = "central_bank"
    SOCIAL_MEDIA = "social_media"
    SEARCH_TRENDS = "search_trends"
    CRYPTO_DATA = "crypto_data"


class ExternalDataPublisher:
    """
    Generic publisher for external market data

    Architecture:
    External Data -> Publisher -> NATS (real-time + JetStream archive)

    Features:
    - Multi data-type support
    - Flexible topic routing
    - Batch publishing
    - Error handling + retry
    """

    def __init__(self, nats_config: Dict[str, Any], kafka_config: Dict[str, Any] = None):
        self.nats_config = nats_config

        self.nats: Optional[NATS] = None

        # Statistics
        self.nats_publish_count = 0
        self.total_published = 0
        self.errors = 0

        logger.info("ExternalDataPublisher initialized (NATS-only mode)")

    async def connect(self):
        """Connect to NATS"""
        if self.nats_config.get('enabled', False):
            try:
                self.nats = NATS()
                # Support new config format with 'url' (can be cluster URLs)
                nats_url = self.nats_config.get('url', 'nats://localhost:4222')
                servers = [url.strip() for url in nats_url.split(',')]

                await self.nats.connect(
                    servers=servers,
                    max_reconnect_attempts=self.nats_config.get('max_reconnect_attempts', -1),
                    reconnect_time_wait=self.nats_config.get('reconnect_time_wait', 2),
                    ping_interval=120
                )
                logger.info(f"Connected to NATS cluster: {len(servers)} nodes")

            except Exception as e:
                logger.error(f"NATS connection failed: {e}")
                logger.warning("Continuing without NATS...")

        if not self.nats:
            logger.error("NATS not available - no message queue!")
            raise RuntimeError("Failed to connect to NATS")

    async def publish(
        self,
        data: Dict[str, Any],
        data_type: DataType,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Publish external data to NATS

        Args:
            data: Data to publish (will be JSON serialized)
            data_type: Type of data (determines topic routing)
            metadata: Optional metadata (source, timestamp, etc.)
        """
        try:
            # Build message
            message = self._build_message(data, data_type, metadata)

            # Get NATS subject
            nats_subject = self._get_nats_subject(data_type)

            message_json = json.dumps(message).encode('utf-8')

            # Publish to NATS (JetStream auto-archives via external_data_stream)
            if self.nats:
                try:
                    await self.nats.publish(nats_subject, message_json)
                    await self.nats.flush()  # Force flush to ensure delivery
                    self.nats_publish_count += 1
                    self.total_published += 1

                    if self.total_published % 100 == 0:
                        logger.info(f"Published {self.total_published} messages | "
                                   f"NATS: {self.nats_publish_count}")
                except Exception as e:
                    self.errors += 1
                    logger.error(f"NATS publish failed: {e}")
            else:
                self.errors += 1
                logger.error(f"NATS not connected - data LOST! Type: {data_type.value}")

        except Exception as e:
            self.errors += 1
            logger.error(f"Error publishing {data_type.value}: {e}")

    async def publish_batch(
        self,
        data_list: List[Dict[str, Any]],
        data_type: DataType,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Publish batch of data

        Args:
            data_list: List of data to publish
            data_type: Type of data
            metadata: Optional metadata
        """
        logger.info(f"Publishing batch of {len(data_list)} {data_type.value} items...")

        for data in data_list:
            await self.publish(data, data_type, metadata)

        logger.info(f"Batch publish complete: {len(data_list)} items")

    def _build_message(
        self,
        data: Dict[str, Any],
        data_type: DataType,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build message with metadata"""
        message = {
            "data": data,
            "metadata": {
                "type": data_type.value,
                "timestamp": datetime.utcnow().isoformat() + 'Z',
                "version": "1.0.0",
                **(metadata or {})
            }
        }
        return message

    def _get_nats_subject(self, data_type: DataType) -> str:
        """
        Get NATS subject for data type

        Subject pattern: market.external.{data_type}
        """
        base = self.nats_config.get('topics', {}).get('base', 'market.external')
        return f"{base}.{data_type.value}"

    async def close(self):
        """Close connections"""
        if self.nats:
            await self.nats.close()
            logger.info("NATS connection closed")

    def get_stats(self) -> Dict[str, int]:
        """Get publisher statistics"""
        return {
            'total_published': self.total_published,
            'nats_publish_count': self.nats_publish_count,
            'errors': self.errors
        }
