"""
Dukascopy Historical Downloader - Main Service
Downloads historical tick data from Dukascopy, aggregates to 1m bars, and publishes to NATS
Refactored to use environment variables (Central Hub v2.0 pattern)
"""
import asyncio
import sys
from datetime import datetime, timedelta
from typing import List, Dict

# Add src to path
sys.path.insert(0, '/app/src')

from config import Config
from downloader import DukascopyDownloader
from decoder import DukascopyDecoder
from gap_detector import GapDetector
from period_tracker import PeriodTracker

# Use shared components
import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..')))
from shared.components.publishers import NATSKafkaPublisher
from shared.components.logging import setup_service_logger, print_startup_banner, print_shutdown_banner

# Setup centralized logging
logger = setup_service_logger(
    service_name='dukascopy-historical-downloader',
    log_level=os.getenv('LOG_LEVEL', 'INFO'),
    log_file='/var/log/dukascopy/downloader.log'
)


class DukascopyHistoricalDownloader:
    """
    Main service for downloading Dukascopy historical data

    Pipeline:
    1. Gap Detection: Find missing dates in ClickHouse market_ticks
    2. Download: Fetch .bi5 files from Dukascopy
    3. Decode: Decompress and parse raw tick data
    4. Publish: Send ticks to NATS → Data Bridge → ClickHouse market_ticks

    Note: NO aggregation here - ticks are stored raw.
    Aggregation to timeframes (1m, 5m, 15m, etc) is done by separate tick-aggregator service.
    """

    def __init__(self, config: Config):
        self.config = config

        # Components
        self.downloader = DukascopyDownloader(max_concurrent=10, rate_limit_per_sec=10)
        self.decoder = DukascopyDecoder()
        self.publisher: NATSKafkaPublisher = None
        self.gap_detector: GapDetector = None
        self.period_tracker = PeriodTracker(storage_path="/data/period_tracker.json")

        # Statistics
        self.stats = {
            "total_ticks_downloaded": 0,
            "total_ticks_published": 0,
            "dates_processed": 0,
            "errors": 0
        }

    async def initialize(self):
        """Initialize all components"""
        print_startup_banner(
            service_name="DUKASCOPY HISTORICAL DOWNLOADER",
            instance_id=self.config.instance_id,
            config_mode="Central Hub + Environment Variables",
            extra_info={"Log Level": self.config.log_level}
        )

        # Initialize ConfigClient (Central Hub connection)
        await self.config.init_async()
        logger.info(f"✅ Configuration loaded from Central Hub + Environment Variables")

        # Initialize downloader
        await self.downloader.connect()

        # Initialize NATS+Kafka publisher (shared component)
        nats_config = self.config.nats_config
        kafka_config = self.config.kafka_config
        self.publisher = NATSKafkaPublisher(
            nats_config=nats_config,
            kafka_config=kafka_config
        )
        await self.publisher.connect()
        logger.info(f"✅ Publisher initialized | NATS: {nats_config.get('url')} | Kafka: {kafka_config.get('brokers')}")

        # Initialize gap detector
        clickhouse_config = self.config.clickhouse_config
        self.gap_detector = GapDetector(clickhouse_config)
        self.gap_detector.connect()

        logger.info("✅ All components initialized")

    async def download_date_range(self, symbol: str, dukascopy_symbol: str, start_date: str, end_date: str):
        """
        Download and process historical tick data for a date range

        Args:
            symbol: Standard symbol format (EUR/USD)
            dukascopy_symbol: Dukascopy format (EURUSD)
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
        """
        logger.info(f"📥 Starting download: {symbol} ({start_date} to {end_date})")

        # Find gaps in market_ticks table
        missing_dates = self.gap_detector.get_date_range_gaps(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            source='dukascopy_historical'
        )

        if not missing_dates:
            logger.info(f"✅ No gaps found for {symbol}")
            return

        logger.info(f"📊 Found {len(missing_dates)} missing dates for {symbol}")

        # Download each missing date
        total_ticks = 0
        for i, date_str in enumerate(missing_dates):
            try:
                # Check if already downloaded
                date = datetime.strptime(date_str, '%Y-%m-%d')
                if self.period_tracker.is_downloaded(dukascopy_symbol, date):
                    logger.info(f"⏭️  Skipping {date_str} (already downloaded)")
                    continue

                # Download all hours for this date
                ticks = await self._download_and_process_date(
                    symbol, dukascopy_symbol, date
                )

                if ticks:
                    # Publish raw ticks to NATS+Kafka (batch 1000 at a time)
                    for i in range(0, len(ticks), 1000):
                        batch = ticks[i:i+1000]
                        for tick in batch:
                            await self.publisher.publish_tick(tick)
                        # Small delay between batches
                        if i + 1000 < len(ticks):
                            await asyncio.sleep(0.01)
                    total_ticks += len(ticks)

                    # Mark as downloaded
                    self.period_tracker.mark_downloaded(dukascopy_symbol, date)

                    # Update statistics
                    self.stats["total_ticks_downloaded"] += len(ticks)
                    self.stats["total_ticks_published"] += len(ticks)
                    self.stats["dates_processed"] += 1

                    logger.info(f"✅ Processed {date_str}: {len(ticks)} ticks")

                # Log progress every 10 dates
                progress_pct = ((i + 1) / len(missing_dates)) * 100
                if (i + 1) % 10 == 0 or (i + 1) == len(missing_dates):
                    logger.info(
                        f"📊 {symbol} progress: {i + 1}/{len(missing_dates)} dates "
                        f"({progress_pct:.1f}%) - {total_ticks:,} ticks"
                    )

            except Exception as e:
                logger.error(f"❌ Error processing {date_str}: {e}")
                self.stats["errors"] += 1
                continue

        logger.info(f"✅ Completed {symbol}: {total_ticks:,} ticks published")

    async def _download_and_process_date(
        self,
        symbol: str,
        dukascopy_symbol: str,
        date: datetime
    ) -> List[Dict]:
        """
        Download and process all hours for a single date

        Args:
            symbol: Standard symbol format (EUR/USD)
            dukascopy_symbol: Dukascopy format (EURUSD)
            date: Date to download

        Returns:
            List of raw ticks (NOT aggregated)
        """
        all_ticks = []

        # Download all 24 hours
        for hour in range(24):
            binary_data = await self.downloader.download_hour(
                dukascopy_symbol,
                date.year,
                date.month,
                date.day,
                hour
            )

            if not binary_data:
                continue

            # Decode ticks
            ticks = self.decoder.decode_bi5(
                binary_data,
                dukascopy_symbol,
                date.year,
                date.month,
                date.day,
                hour
            )

            if not ticks:
                continue

            # Set symbol in standard format (EUR/USD)
            for tick in ticks:
                tick['symbol'] = symbol

            all_ticks.extend(ticks)

        return all_ticks


    async def run_initial_download(self):
        """
        Run initial download for all pairs

        Downloads full historical range defined in config
        """
        logger.info("🚀 Starting initial historical download")

        download_config = self.config.download_config
        start_date = download_config.get('start_date', '2015-01-01')
        end_date = download_config.get('end_date', datetime.now().strftime('%Y-%m-%d'))

        # Process each pair
        for pair in self.config.trading_pairs:
            try:
                await self.download_date_range(
                    pair.symbol,
                    pair.dukascopy_symbol,
                    start_date,
                    end_date
                )
            except Exception as e:
                logger.error(f"❌ Error processing {pair.symbol}: {e}")
                continue

        logger.info("✅ Initial download complete")

    async def run_gap_check(self):
        """
        Run gap check for all pairs

        Scans recent period for gaps and fills them
        """
        logger.info("🔍 Starting gap check")

        # Check last 90 days
        end_date = datetime.now()
        start_date = end_date - timedelta(days=90)

        for pair in self.config.trading_pairs:
            try:
                await self.download_date_range(
                    pair.symbol,
                    pair.dukascopy_symbol,
                    start_date.strftime('%Y-%m-%d'),
                    end_date.strftime('%Y-%m-%d')
                )
            except Exception as e:
                logger.error(f"❌ Gap check error for {pair.symbol}: {e}")
                continue

        logger.info("✅ Gap check complete")

    async def cleanup(self):
        """Cleanup and close connections"""
        logger.info("Cleaning up...")

        if self.downloader:
            await self.downloader.close()

        if self.publisher:
            await self.publisher.close()

        if self.gap_detector:
            self.gap_detector.close()

        # Log final statistics with shared banner
        print_shutdown_banner(
            service_name="DUKASCOPY HISTORICAL DOWNLOADER",
            stats={
                "Ticks downloaded": self.stats['total_ticks_downloaded'],
                "Ticks published": self.stats['total_ticks_published'],
                "Dates processed": self.stats['dates_processed'],
                "Errors": self.stats['errors']
            }
        )


async def main():
    """Main entry point"""
    # Load config
    config = Config(config_path="/app/config/pairs.yaml")

    # Initialize service
    service = DukascopyHistoricalDownloader(config)
    await service.initialize()

    try:
        # Run based on schedule config
        schedule_config = config.schedule_config
        initial_download = schedule_config.get('initial_download', {})
        gap_check = schedule_config.get('gap_check', {})

        # Run initial download once on startup
        if initial_download.get('on_startup', True):
            logger.info("🚀 Running initial download (one-time)")
            await service.run_initial_download()
            logger.info("✅ Initial download complete")

        # Continuous monitoring loop
        if gap_check.get('enabled', True):
            interval_hours = gap_check.get('interval_hours', 24)
            logger.info(f"🔄 Starting continuous gap monitoring (every {interval_hours} hours)")

            while True:
                try:
                    # Run gap check
                    await service.run_gap_check()

                    # Wait for next check
                    logger.info(f"⏰ Next gap check in {interval_hours} hours...")
                    await asyncio.sleep(interval_hours * 3600)

                except Exception as e:
                    logger.error(f"❌ Error in monitoring loop: {e}", exc_info=True)
                    # Wait 5 minutes before retry on error
                    logger.info("⏰ Retrying in 5 minutes...")
                    await asyncio.sleep(300)
        else:
            logger.info("ℹ️  Gap check disabled. Service will exit after initial download.")

    except KeyboardInterrupt:
        logger.info("Received interrupt signal, shutting down...")
    except Exception as e:
        logger.error(f"❌ Service error: {e}", exc_info=True)
    finally:
        await service.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
