"""
Generic NATS+Kafka Publisher for Market Data
Dual messaging: NATS (real-time streaming) + Kafka (persistence/archive)
"""
import asyncio
import json
import logging
from typing import Optional, Dict, Any
from nats.aio.client import Client as NATS
from kafka import KafkaProducer

logger = logging.getLogger(__name__)


class NATSKafkaPublisher:
    """
    Dual publisher for market data with NATS+Kafka

    Architecture:
    - NATS: Real-time streaming to subscribers (low latency)
    - Kafka: Persistent archive for gap filling and replay

    Usage:
        publisher = NATSKafkaPublisher(nats_config, kafka_config)
        await publisher.connect()
        await publisher.publish_tick(tick_data)
        await publisher.close()

    Features:
    - NATS cluster support (automatic failover)
    - Kafka broker support (persistent storage)
    - Graceful degradation (continues if one fails)
    - Statistics tracking
    """

    def __init__(self, nats_config: Dict[str, Any], kafka_config: Dict[str, Any]):
        """
        Initialize publisher with NATS and Kafka configs

        Args:
            nats_config: {
                'url': 'nats://nats-1:4222,nats://nats-2:4222,nats://nats-3:4222',
                'max_reconnect_attempts': -1,
                'reconnect_time_wait': 2
            }
            kafka_config: {
                'brokers': ['kafka-1:9092', 'kafka-2:9092'],
                'client_id': 'polygon-live-collector',
                'compression_type': 'lz4'
            }
        """
        self.nats_config = nats_config
        self.kafka_config = kafka_config

        self.nats: Optional[NATS] = None
        self.kafka: Optional[KafkaProducer] = None

        # Statistics
        self.nats_publish_count = 0
        self.kafka_publish_count = 0
        self.total_published = 0
        self.errors = 0

        logger.info("NATSKafkaPublisher initialized")

    async def connect(self):
        """Connect to NATS cluster and Kafka brokers"""
        # Connect to NATS (real-time streaming)
        try:
            self.nats = NATS()

            # Parse NATS URLs - support both single URL and cluster formats
            nats_url = self.nats_config.get('url', 'nats://nats-1:4222')

            if ',' in nats_url:
                # Cluster mode: split comma-separated URLs into array
                nats_servers = [url.strip() for url in nats_url.split(',')]
                logger.info(f"✅ Connecting to NATS cluster ({len(nats_servers)} nodes)")
            else:
                # Single server mode
                nats_servers = [nats_url]
                logger.info(f"✅ Connecting to NATS: {nats_url}")

            await self.nats.connect(
                servers=nats_servers,
                max_reconnect_attempts=self.nats_config.get('max_reconnect_attempts', -1),
                reconnect_time_wait=self.nats_config.get('reconnect_time_wait', 2),
                ping_interval=120
            )
            logger.info(f"✅ NATS connected (real-time streaming)")

        except Exception as e:
            logger.error(f"❌ NATS connection FAILED: {e}")
            logger.warning("⚠️  Continuing without NATS...")

        # Connect to Kafka (persistence/archive)
        try:
            brokers = self.kafka_config.get('brokers', ['kafka:9092'])

            self.kafka = KafkaProducer(
                bootstrap_servers=brokers,
                value_serializer=lambda v: json.dumps(v).encode('utf-8'),
                compression_type=self.kafka_config.get('compression_type', 'lz4'),
                client_id=self.kafka_config.get('client_id', 'market-data-publisher')
            )
            logger.info(f"✅ Kafka connected: {brokers} (persistence)")

        except Exception as e:
            logger.error(f"❌ Kafka connection FAILED: {e}")
            logger.warning("⚠️  Continuing without Kafka...")

        # Check if at least one connection succeeded
        if not self.nats and not self.kafka:
            raise RuntimeError("❌ Both NATS and Kafka failed - no messaging available!")

    async def publish_tick(self, tick_data: Dict[str, Any]):
        """
        Publish tick data to NATS+Kafka

        NATS Subject: ticks.{symbol} (e.g., ticks.EURUSD)
        Kafka Topic: tick_archive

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
        # Get symbol (remove "/" if present: EUR/USD → EURUSD)
        symbol = tick_data.get('symbol', '').replace('/', '')

        # NATS subject: ticks.{symbol}
        nats_subject = f"ticks.{symbol}"

        # Kafka topic: tick_archive (all symbols)
        kafka_topic = "tick_archive"

        # Add metadata
        tick_data['_transport'] = 'nats_kafka'

        message_json = json.dumps(tick_data).encode('utf-8')

        # Publish to NATS (primary, real-time)
        nats_success = False
        if self.nats:
            try:
                await self.nats.publish(nats_subject, message_json)
                self.nats_publish_count += 1
                nats_success = True

                # Log progress
                if self.nats_publish_count % 10000 == 0:
                    logger.info(f"📤 NATS published {self.nats_publish_count} ticks")

            except Exception as e:
                logger.error(f"❌ NATS publish failed for {symbol}: {e}")

        # Publish to Kafka (backup, persistence)
        kafka_success = False
        if self.kafka:
            try:
                # Send message (async batching)
                future = self.kafka.send(kafka_topic, value=tick_data)

                # Flush in executor (sync → async)
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self.kafka.flush)

                self.kafka_publish_count += 1
                kafka_success = True

                # Log progress
                if self.kafka_publish_count % 10000 == 0:
                    logger.info(f"📦 Kafka archived {self.kafka_publish_count} ticks")

            except Exception as e:
                logger.error(f"❌ Kafka publish failed for {symbol}: {e}")

        # Check success
        if nats_success or kafka_success:
            self.total_published += 1
        else:
            self.errors += 1
            logger.error(f"❌ BOTH NATS and Kafka failed - tick data LOST! Symbol: {symbol}")

    async def publish_aggregate(self, aggregate_data: Dict[str, Any]):
        """
        Publish OHLCV aggregate data to NATS+Kafka

        NATS Subject: bars.{symbol}.{timeframe} (e.g., bars.EURUSD.1m)
        Kafka Topic: aggregate_archive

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

        # Kafka topic: aggregate_archive (all symbols/timeframes)
        kafka_topic = "aggregate_archive"

        # Add metadata
        aggregate_data['_transport'] = 'nats_kafka'

        message_json = json.dumps(aggregate_data).encode('utf-8')

        # Publish to NATS
        nats_success = False
        if self.nats:
            try:
                await self.nats.publish(nats_subject, message_json)
                self.nats_publish_count += 1
                nats_success = True
            except Exception as e:
                logger.error(f"❌ NATS publish failed for {symbol}.{timeframe}: {e}")

        # Publish to Kafka
        kafka_success = False
        if self.kafka:
            try:
                future = self.kafka.send(kafka_topic, value=aggregate_data)
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self.kafka.flush)
                self.kafka_publish_count += 1
                kafka_success = True
            except Exception as e:
                logger.error(f"❌ Kafka publish failed for {symbol}.{timeframe}: {e}")

        # Check success
        if nats_success or kafka_success:
            self.total_published += 1
        else:
            self.errors += 1
            logger.error(f"❌ BOTH NATS and Kafka failed - aggregate LOST! {symbol}.{timeframe}")

    async def close(self):
        """Close NATS and Kafka connections"""
        logger.info("Closing NATS+Kafka connections...")

        if self.nats:
            await self.nats.close()
            logger.info("✅ NATS connection closed")

        if self.kafka:
            self.kafka.close()
            logger.info("✅ Kafka connection closed")

    def get_stats(self) -> Dict[str, Any]:
        """Get publisher statistics"""
        return {
            'total_published': self.total_published,
            'nats_publish_count': self.nats_publish_count,
            'kafka_publish_count': self.kafka_publish_count,
            'errors': self.errors,
            'nats_connected': self.nats is not None and self.nats.is_connected,
            'kafka_connected': self.kafka is not None
        }
