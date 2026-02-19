"""
NATS Publisher for Market Data
Real-time streaming via NATS (JetStream handles archival)

Migrated from dual NATS+Kafka to NATS-only.
JetStream streams replace Kafka for tick_archive and aggregate_archive.
"""
import asyncio
import json
import logging
from typing import Optional, Dict, Any
from nats.aio.client import Client as NATS

logger = logging.getLogger(__name__)


class NATSKafkaPublisher:
    """
    Publisher for market data via NATS

    Architecture:
    - NATS: Real-time streaming to subscribers (low latency)
    - JetStream: Persistent archive for gap filling and replay

    Usage:
        publisher = NATSKafkaPublisher(nats_config)
        await publisher.connect()
        await publisher.publish_tick(tick_data)
        await publisher.close()

    Features:
    - NATS cluster support (automatic failover)
    - JetStream archive (replaces Kafka)
    - Statistics tracking
    """

    def __init__(self, nats_config: Dict[str, Any], kafka_config: Dict[str, Any] = None):
        """
        Initialize publisher with NATS config

        Args:
            nats_config: {
                'url': 'nats://nats-1:4222,nats://nats-2:4222,nats://nats-3:4222',
                'max_reconnect_attempts': -1,
                'reconnect_time_wait': 2
            }
            kafka_config: Ignored (kept for backward compatibility)
        """
        self.nats_config = nats_config

        self.nats: Optional[NATS] = None

        # Statistics
        self.nats_publish_count = 0
        self.total_published = 0
        self.errors = 0

        logger.info("NATSKafkaPublisher initialized (NATS-only mode)")

    async def connect(self):
        """Connect to NATS cluster"""
        try:
            self.nats = NATS()

            # Parse NATS URLs - support both single URL and cluster formats
            nats_url = self.nats_config.get('url', 'nats://nats-1:4222')

            if ',' in nats_url:
                # Cluster mode: split comma-separated URLs into array
                nats_servers = [url.strip() for url in nats_url.split(',')]
                logger.info(f"Connecting to NATS cluster ({len(nats_servers)} nodes)")
            else:
                # Single server mode
                nats_servers = [nats_url]
                logger.info(f"Connecting to NATS: {nats_url}")

            await self.nats.connect(
                servers=nats_servers,
                max_reconnect_attempts=self.nats_config.get('max_reconnect_attempts', -1),
                reconnect_time_wait=self.nats_config.get('reconnect_time_wait', 2),
                ping_interval=120
            )
            logger.info(f"NATS connected (real-time streaming + JetStream archive)")

        except Exception as e:
            logger.error(f"NATS connection FAILED: {e}")
            raise RuntimeError(f"NATS connection failed - no messaging available: {e}")

    async def publish_tick(self, tick_data: Dict[str, Any]):
        """
        Publish tick data to NATS

        NATS Subject: ticks.{symbol} (e.g., ticks.EURUSD)
        JetStream: tick_archive_stream captures ticks.> automatically

        Args:
            tick_data: {
                'symbol': 'EUR/USD',
                'timestamp': datetime,
                'bid': 1.09990,
                'ask': 1.10000,
                'volume': 2.0,
                'source': 'polygon_live'
            }
        """
        # Get symbol (remove "/" if present: EUR/USD -> EURUSD)
        symbol = tick_data.get('symbol', '').replace('/', '')

        # NATS subject: ticks.{symbol}
        nats_subject = f"ticks.{symbol}"

        # Add metadata
        tick_data['_transport'] = 'nats'

        message_json = json.dumps(tick_data).encode('utf-8')

        # Publish to NATS (JetStream auto-archives via tick_archive_stream)
        if self.nats:
            try:
                await self.nats.publish(nats_subject, message_json)
                self.nats_publish_count += 1
                self.total_published += 1

                # Log progress
                if self.nats_publish_count % 10000 == 0:
                    logger.info(f"NATS published {self.nats_publish_count} ticks")

            except Exception as e:
                self.errors += 1
                logger.error(f"NATS publish failed for {symbol}: {e}")
        else:
            self.errors += 1
            logger.error(f"NATS not connected - tick data LOST! Symbol: {symbol}")

    async def publish_aggregate(self, aggregate_data: Dict[str, Any]):
        """
        Publish OHLCV aggregate data to NATS

        NATS Subject: bars.{symbol}.{timeframe} (e.g., bars.EURUSD.1m)
        JetStream: aggregate_archive_stream captures bars.> automatically

        Args:
            aggregate_data: {
                'symbol': 'EUR/USD',
                'timeframe': '1m',
                'timestamp': datetime,
                'open': 1.09990,
                'high': 1.10010,
                'low': 1.09980,
                'close': 1.10000,
                'volume': 100.0,
                'source': 'tick_aggregator'
            }
        """
        # Get symbol and timeframe
        symbol = aggregate_data.get('symbol', '').replace('/', '')
        timeframe = aggregate_data.get('timeframe', '1s')

        # NATS subject: bars.{symbol}.{timeframe}
        nats_subject = f"bars.{symbol}.{timeframe}"

        # Add metadata
        aggregate_data['_transport'] = 'nats'

        message_json = json.dumps(aggregate_data).encode('utf-8')

        # Publish to NATS (JetStream auto-archives via aggregate_archive_stream)
        if self.nats:
            try:
                await self.nats.publish(nats_subject, message_json)
                self.nats_publish_count += 1
                self.total_published += 1
            except Exception as e:
                self.errors += 1
                logger.error(f"NATS publish failed for {symbol}.{timeframe}: {e}")
        else:
            self.errors += 1
            logger.error(f"NATS not connected - aggregate LOST! {symbol}.{timeframe}")

    async def close(self):
        """Close NATS connection"""
        logger.info("Closing NATS connection...")

        if self.nats:
            await self.nats.close()
            logger.info("NATS connection closed")

    def get_stats(self) -> Dict[str, Any]:
        """Get publisher statistics"""
        return {
            'total_published': self.total_published,
            'nats_publish_count': self.nats_publish_count,
            'errors': self.errors,
            'nats_connected': self.nats is not None and self.nats.is_connected
        }


# Alias for forward compatibility
NATSPublisher = NATSKafkaPublisher
