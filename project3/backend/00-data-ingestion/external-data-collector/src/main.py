#!/usr/bin/env python3
"""
External Data Collector - Economic Calendar & Market Data
Real-time and historical data collection for trading system
Refactored to use environment variables (Central Hub v2.0 pattern)
"""
import asyncio
import signal
import sys
import os
from datetime import datetime
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))
# Add shared components to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config import Config
from scrapers.mql5_historical_scraper import MQL5HistoricalScraper
from scrapers.forexfactory_scraper import ForexFactoryScraper
from scrapers.tradingview_scraper import TradingViewScraper  # NEW: TradingView API
from scrapers.fred_economic import FREDEconomicCollector
from scrapers.coingecko_sentiment import CoinGeckoSentimentCollector
from scrapers.fear_greed_index import FearGreedIndexCollector
from scrapers.yahoo_finance_commodity import YahooFinanceCommodityCollector
from scrapers.market_sessions import MarketSessionsCollector
from publishers import ExternalDataPublisher
from shared.components.logging import setup_service_logger, print_startup_banner, print_shutdown_banner

# Setup centralized logging
logger = setup_service_logger(
    service_name='external-data-collector',
    log_level=os.getenv('LOG_LEVEL', 'INFO'),
    log_file='/var/log/external/data_collector.log'
)


class ExternalDataCollector:
    """Main External Data Collector service"""

    def __init__(self):
        self.config = Config()
        self.scrapers = {}
        self.publisher = None
        self._config_initialized = False

        self.start_time = datetime.now()
        self.is_running = False
        self.metrics = {
            'events_scraped': 0,
            'dates_tracked': 0,
            'errors': 0,
            'last_scrape': None
        }

        print_startup_banner(
            service_name="EXTERNAL DATA COLLECTOR",
            instance_id=self.config.instance_id,
            config_mode="Central Hub + Environment Variables",
            extra_info={"Log Level": self.config.log_level}
        )

    async def start(self):
        """Start the collector"""
        try:
            logger.info("🚀 Starting External Data Collector...")

            # Initialize ConfigClient (Central Hub connection)
            if not self._config_initialized:
                await self.config.init_async()
                self._config_initialized = True

            # Initialize scrapers
            await self._initialize_scrapers()

            # Start scraping loops
            self.is_running = True
            scraping_tasks = []

            for scraper_name, scraper in self.scrapers.items():
                task = asyncio.create_task(
                    self._scraping_loop(scraper_name, scraper)
                )
                scraping_tasks.append(task)

            # Start metrics reporting loop
            metrics_task = asyncio.create_task(self._metrics_loop())
            scraping_tasks.append(metrics_task)

            logger.info(f"✅ External Data Collector started with {len(self.scrapers)} scrapers")

            # Keep running
            await asyncio.gather(*scraping_tasks, return_exceptions=True)

        except Exception as e:
            logger.error(f"❌ Failed to start collector: {e}", exc_info=True)
            raise

    async def _initialize_scrapers(self):
        """Initialize all enabled scrapers"""
        logger.info("🔧 Initializing scrapers...")

        # Initialize NATS+Kafka publisher if enabled
        nats_config = self.config.nats_config
        kafka_config = self.config.kafka_config

        if nats_config.get('enabled') or kafka_config.get('enabled'):
            logger.info("📡 Initializing NATS+Kafka publisher...")
            self.publisher = ExternalDataPublisher(nats_config, kafka_config)
            await self.publisher.connect()
            logger.info(f"✅ Publisher initialized | NATS: {nats_config.get('enabled')} | Kafka: {kafka_config.get('enabled')}")

        for scraper_config in self.config.scrapers:
            scraper_name = None
            scraper = None

            # MQL5 Economic Calendar
            if scraper_config.source == 'mql5.com':
                db_conn = self.config.get_db_connection_string()

                scraper = MQL5HistoricalScraper(
                    db_connection_string=db_conn,
                    publisher=self.publisher
                )
                scraper_name = 'mql5_economic_calendar'
                logger.info(f"✅ MQL5 Economic Calendar | Parser: BeautifulSoup | DB: {bool(db_conn)}")

            # TradingView Economic Calendar (API-based, replaces ForexFactory)
            elif scraper_config.source == 'forexfactory.com' or scraper_config.source == 'tradingview.com':
                db_conn = self.config.get_db_connection_string()

                # Use TradingView scraper (no Cloudflare, simple HTTP API)
                scraper = TradingViewScraper(
                    db_connection_string=db_conn,
                    publisher=self.publisher
                )
                scraper_name = 'tradingview_economic_calendar'
                logger.info(f"✅ TradingView Economic Calendar | API: HTTP | No Browser Needed")

            # FRED Economic Indicators
            elif scraper_config.source == 'fred.stlouisfed.org':
                fred_api_key = scraper_config.api_key
                indicators = scraper_config.indicators

                scraper = FREDEconomicCollector(
                    api_key=fred_api_key,
                    indicators=indicators,
                    publisher=self.publisher
                )
                await scraper.initialize()
                scraper_name = 'fred_economic'
                logger.info(f"✅ FRED Economic | Indicators: {len(indicators)}")

            # CoinGecko Crypto Sentiment
            elif scraper_config.source == 'coingecko.com':
                coins = scraper_config.coins

                scraper = CoinGeckoSentimentCollector(
                    coins=coins,
                    publisher=self.publisher
                )
                await scraper.initialize()
                scraper_name = 'coingecko_sentiment'
                logger.info(f"✅ CoinGecko Sentiment | Coins: {len(coins)}")

            # Fear & Greed Index
            elif scraper_config.source == 'alternative.me':
                scraper = FearGreedIndexCollector(publisher=self.publisher)
                await scraper.initialize()
                scraper_name = 'fear_greed_index'
                logger.info(f"✅ Fear & Greed Index")

            # Yahoo Finance Commodities
            elif scraper_config.source == 'finance.yahoo.com':
                symbols = scraper_config.symbols

                scraper = YahooFinanceCommodityCollector(
                    symbols=symbols,
                    publisher=self.publisher
                )
                await scraper.initialize()
                scraper_name = 'yahoo_finance_commodity'
                logger.info(f"✅ Yahoo Finance | Commodities: {len(symbols)}")

            # Market Sessions
            elif scraper_config.source == 'market_sessions':
                sessions = scraper_config.sessions

                scraper = MarketSessionsCollector(
                    sessions=sessions,
                    publisher=self.publisher
                )
                scraper_name = 'market_sessions'
                logger.info(f"✅ Market Sessions | Sessions: {len(sessions)}")

            # Store scraper if initialized
            if scraper and scraper_name:
                self.scrapers[scraper_name] = {
                    'scraper': scraper,
                    'config': scraper_config,
                    'last_run': None
                }

        logger.info(f"✅ Initialized {len(self.scrapers)} collectors")

        # Run backfill if enabled and first time
        if self.config.backfill_config.get('enabled', False):
            await self._run_initial_backfill()

    async def _run_initial_backfill(self):
        """Run initial historical backfill"""
        logger.info("📊 Running initial historical backfill...")

        months_back = self.config.backfill_config.get('months_back', 12)

        # Try TradingView first (has historical support, no Cloudflare!)
        if 'tradingview_economic_calendar' in self.scrapers:
            scraper_data = self.scrapers['tradingview_economic_calendar']
            scraper = scraper_data['scraper']

            try:
                # Calculate date range
                from datetime import date, timedelta
                end_date = date.today()
                start_date = end_date - timedelta(days=months_back * 30)

                logger.info(f"🔄 TradingView historical backfill: {start_date} to {end_date}")

                # Run in executor since backfill_historical is sync
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(
                    None,
                    scraper.backfill_historical,
                    start_date,
                    end_date,
                    30  # chunk_days
                )
                logger.info("✅ TradingView backfill completed")
            except Exception as e:
                logger.error(f"❌ TradingView backfill failed: {e}", exc_info=True)
                self.metrics['errors'] += 1

        # MQL5 backfill (forward-only, no historical support)
        elif 'mql5_economic_calendar' in self.scrapers:
            logger.warning("⚠️  MQL5 does not support historical backfill (forward-only)")
            logger.info("ℹ️  MQL5 will scrape upcoming events only")

    async def _scraping_loop(self, scraper_name: str, scraper_data: dict):
        """Main scraping loop for a scraper"""
        scraper = scraper_data['scraper']
        config = scraper_data['config']
        interval = config.scrape_interval

        logger.info(f"🔄 Starting scraping loop for {scraper_name} (interval: {interval}s)")

        iteration = 0
        while self.is_running:
            iteration += 1
            try:
                logger.debug(f"🔄 {scraper_name} iteration {iteration} starting...")

                # MQL5 scraper uses update_recent_actuals + scrape_upcoming
                if scraper_name == 'mql5_economic_calendar':
                    # Update zone: 7 days back (catch actual values)
                    await scraper.update_recent_actuals(days_back=7)

                    # Upcoming zone: 14 days forward (get forecasts)
                    await scraper.scrape_upcoming(days_forward=14)

                    # Get coverage stats
                    stats = await scraper.tracker.get_coverage_stats()
                    self.metrics['events_scraped'] = stats.get('total_events', 0)
                    self.metrics['dates_tracked'] = stats.get('total_dates', 0)

                # TradingView scraper - scrape upcoming events (14 days)
                elif scraper_name == 'tradingview_economic_calendar':
                    from datetime import date, timedelta
                    from publishers.nats_kafka_publisher import DataType

                    # Scrape upcoming 14 days
                    today = date.today()
                    end_date = today + timedelta(days=14)

                    # Run in executor since scrape_date_range is sync
                    loop = asyncio.get_event_loop()
                    events = await loop.run_in_executor(
                        None,
                        scraper.scrape_date_range,
                        today,
                        end_date
                    )

                    logger.info(f"   📊 Scraped {len(events)} events from TradingView")

                    # Publish events (TradingView doesn't auto-publish)
                    if self.publisher and events:
                        await self.publisher.publish_batch(events, DataType.ECONOMIC_CALENDAR)
                        logger.info(f"   📤 Published {len(events)} events to NATS+Kafka")

                # All other collectors use collect()
                else:
                    await scraper.collect()

                # Update metrics
                scraper_data['last_run'] = datetime.now()
                self.metrics['last_scrape'] = datetime.now().isoformat()

                logger.info(f"✅ {scraper_name} completed (iteration {iteration})")

            except asyncio.CancelledError:
                logger.info(f"🛑 {scraper_name} loop cancelled")
                break

            except Exception as e:
                logger.error(f"❌ Scraping error for {scraper_name} (iteration {iteration}): {e}", exc_info=True)
                self.metrics['errors'] += 1
                # Continue loop even on error

            # Wait for next scrape
            try:
                logger.debug(f"⏳ {scraper_name} sleeping for {interval}s...")
                await asyncio.sleep(interval)
            except asyncio.CancelledError:
                logger.info(f"🛑 {scraper_name} sleep cancelled")
                break

        logger.info(f"🛑 {scraper_name} scraping loop stopped after {iteration} iterations")

    async def _metrics_loop(self):
        """Log periodic metrics (every 30 seconds)"""
        while self.is_running:
            try:
                await asyncio.sleep(30)

                # Log metrics
                logger.info(
                    f"📊 Metrics | Events: {self.metrics['events_scraped']:,} | "
                    f"Dates tracked: {self.metrics['dates_tracked']:,} | "
                    f"Errors: {self.metrics['errors']} | "
                    f"Last scrape: {self.metrics['last_scrape'] or 'N/A'}"
                )

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"❌ Metrics logging error: {e}")

    async def stop(self):
        """Graceful shutdown"""
        logger.info("🛑 Stopping External Data Collector...")
        self.is_running = False

        # Close MQL5 scraper browser (Playwright)
        if 'mql5_economic_calendar' in self.scrapers:
            try:
                scraper = self.scrapers['mql5_economic_calendar']['scraper']
                await scraper.close_browser()
                logger.info("✅ MQL5 browser closed")
            except Exception as e:
                logger.error(f"⚠️ Failed to close MQL5 browser: {e}")

        # Close ForexFactory scraper browser (Playwright)
        if 'forexfactory_economic_calendar' in self.scrapers:
            try:
                scraper = self.scrapers['forexfactory_economic_calendar']['scraper']
                await scraper.close_browser()
                logger.info("✅ ForexFactory browser closed")
            except Exception as e:
                logger.error(f"⚠️ Failed to close ForexFactory browser: {e}")

        # Close publisher
        if self.publisher:
            try:
                await self.publisher.close()
                logger.info("✅ NATS+Kafka publisher closed")
            except Exception as e:
                logger.error(f"⚠️ Failed to close publisher: {e}")

        # Print shutdown banner with final statistics
        print_shutdown_banner(
            service_name="EXTERNAL DATA COLLECTOR",
            stats={
                "Events scraped": self.metrics['events_scraped'],
                "Dates tracked": self.metrics['dates_tracked'],
                "Errors": self.metrics['errors']
            }
        )


# Global instance for signal handling
collector = None


async def main():
    """Main entry point"""
    global collector

    try:
        # Create collector
        collector = ExternalDataCollector()

        # Setup signal handlers
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(
                sig,
                lambda: asyncio.create_task(collector.stop())
            )

        # Start collector
        await collector.start()

    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
    finally:
        if collector:
            await collector.stop()


if __name__ == '__main__':
    asyncio.run(main())
