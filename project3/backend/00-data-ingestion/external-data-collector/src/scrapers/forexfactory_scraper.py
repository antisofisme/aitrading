"""
ForexFactory Economic Calendar Scraper
Supports historical backfill from 2015+ with full stealth mode + WARP proxy
"""
import asyncio
import os
import random
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional
from playwright.async_api import async_playwright
from playwright_stealth import stealth_async
from bs4 import BeautifulSoup

# Import DataType for publishing
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from publishers.nats_kafka_publisher import DataType


class ForexFactoryScraper:
    """
    ForexFactory calendar scraper with anti-detection (stealth mode)

    URL Format: https://www.forexfactory.com/calendar?week=oct19.2025
    Historical support: YES (tested back to 2015)
    """

    def __init__(self, db_connection_string: str = None, publisher=None):
        self.base_url = "https://www.forexfactory.com/calendar"
        self.db_connection_string = db_connection_string
        self.publisher = publisher

        self.playwright = None
        self.browser = None
        self.context = None

        print("✅ ForexFactory scraper initialized (stealth mode)")

    async def init_browser(self):
        """Initialize browser with FULL stealth mode + WARP proxy"""
        if not self.playwright:
            self.playwright = await async_playwright().start()

            # Launch with enhanced anti-detection + network fix
            self.browser = await self.playwright.chromium.launch(
                headless=True,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-features=IsolateOrigins,site-per-process',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-accelerated-2d-canvas',
                    '--no-first-run',
                    '--no-zygote',
                    '--disable-gpu',
                    '--disable-web-security',
                    '--disable-features=VizDisplayCompositor',
                    '--ignore-certificate-errors',
                    '--disable-extensions',
                    '--disable-background-networking',
                    '--disable-default-apps'
                ]
            )

            # Get proxy from environment (WARP SOCKS5)
            https_proxy = os.getenv('HTTPS_PROXY', '')
            proxy_config = None

            if https_proxy:
                # Parse socks5://suho-warp:1080 → server: socks5://suho-warp:1080
                proxy_config = {'server': https_proxy}
                print(f"✅ Using WARP proxy: {https_proxy}")

            # Create persistent context with cookies + WARP proxy
            self.context = await self.browser.new_context(
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                viewport={'width': 1920, 'height': 1080},
                locale='en-US',
                timezone_id='America/New_York',
                permissions=['geolocation'],
                geolocation={'latitude': 40.7128, 'longitude': -74.0060},  # New York
                color_scheme='light',
                proxy=proxy_config  # Enable WARP proxy
            )

            print("✅ ForexFactory browser initialized (full stealth + WARP)")

    async def close_browser(self):
        """Close browser gracefully"""
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
        print("✅ ForexFactory browser closed")

    def get_week_url(self, target_date: date) -> str:
        """
        Get ForexFactory URL for a specific date
        Format: https://www.forexfactory.com/calendar?week=oct19.2025
        """
        month_abbr = target_date.strftime('%b').lower()  # oct
        day = target_date.day  # 19
        year = target_date.year  # 2025

        return f"{self.base_url}?week={month_abbr}{day}.{year}"

    async def fetch_week(self, target_date: date) -> str:
        """
        Fetch ForexFactory calendar HTML with full stealth

        Args:
            target_date: Date within the week to fetch

        Returns:
            HTML content
        """
        url = self.get_week_url(target_date)
        print(f"   📡 Fetching: {url}")

        try:
            # Initialize browser if needed
            if not self.browser:
                await self.init_browser()

            # Create new page with stealth
            page = await self.context.new_page()

            # Apply playwright-stealth (auto-fix ALL fingerprints)
            await stealth_async(page)

            # Additional manual stealth
            await page.add_init_script("""
                // Hide webdriver
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });

                // Fake plugins
                Object.defineProperty(navigator, 'plugins', {
                    get: () => [1, 2, 3, 4, 5]
                });

                // Fake languages
                Object.defineProperty(navigator, 'languages', {
                    get: () => ['en-US', 'en']
                });

                // Override chrome detection
                window.chrome = {
                    runtime: {}
                };
            """)

            # Random delay before navigation (human-like)
            await asyncio.sleep(random.uniform(2, 4))

            # Navigate with networkidle for full JavaScript loading
            await page.goto(url, wait_until='networkidle', timeout=90000)

            # Additional wait for dynamic content
            await asyncio.sleep(random.uniform(3, 5))

            # Wait for calendar table with multiple strategies
            calendar_loaded = False
            try:
                # Try primary selector
                await page.wait_for_selector('table.calendar__table', timeout=15000)
                calendar_loaded = True
                print("   ✅ Calendar table loaded (primary selector)")
            except:
                # Try alternative selectors
                try:
                    await page.wait_for_selector('table[class*="calendar"]', timeout=5000)
                    calendar_loaded = True
                    print("   ✅ Calendar table loaded (alternative selector)")
                except:
                    # Try waiting for any table with calendar class
                    try:
                        await page.wait_for_selector('.calendar__row', timeout=5000)
                        calendar_loaded = True
                        print("   ✅ Calendar rows loaded")
                    except:
                        print("   ⚠️  Calendar table not found - will try parsing anyway")

            # Random scroll (human-like behavior)
            await page.evaluate('window.scrollTo(0, document.body.scrollHeight / 2)')
            await asyncio.sleep(random.uniform(1, 2))

            # Scroll back to top
            await page.evaluate('window.scrollTo(0, 0)')
            await asyncio.sleep(random.uniform(0.5, 1))

            # Get HTML
            html = await page.content()
            await page.close()

            print(f"   ✅ Received {len(html)} bytes")

            return html

        except Exception as e:
            print(f"   ❌ Fetch error: {e}")
            return ""

    def parse_html(self, html: str, week_start: date) -> List[Dict[str, Any]]:
        """
        Parse ForexFactory HTML structure

        ForexFactory uses: <tr class="calendar__row"> for each event

        Args:
            html: HTML content
            week_start: Start date of the week (for date reconstruction)

        Returns:
            List of parsed events
        """
        soup = BeautifulSoup(html, 'lxml')

        # Find all calendar rows
        rows = soup.find_all('tr', class_='calendar__row')
        print(f"🔍 Found {len(rows)} event rows in HTML")

        # Debug: If no rows found, try alternative selectors
        if len(rows) == 0:
            print("   🔍 Trying alternative row selectors...")

            # Try without double underscore
            rows = soup.find_all('tr', class_='calendar-row')
            if rows:
                print(f"   ✅ Found {len(rows)} rows with 'calendar-row' class")

            # Try any tr with calendar in class name
            if not rows:
                rows = soup.find_all('tr', class_=lambda x: x and 'calendar' in x)
                if rows:
                    print(f"   ✅ Found {len(rows)} rows with 'calendar' in class")

            # Save HTML for debugging if still no rows
            if not rows:
                debug_file = f"/app/data/debug_{week_start.isoformat()}.html"
                try:
                    with open(debug_file, 'w', encoding='utf-8') as f:
                        f.write(html)
                    print(f"   💾 Saved HTML to {debug_file} for debugging")
                except Exception as e:
                    print(f"   ⚠️  Could not save debug HTML: {e}")

        events = []
        current_date = week_start

        for row in rows:
            try:
                event = {}

                # Extract date (if present in row)
                date_cell = row.find('td', class_='calendar__date')
                if date_cell and date_cell.get_text(strip=True):
                    date_text = date_cell.get_text(strip=True)
                    # Parse date like "Mon Oct 20" or "Tue Oct 21"
                    try:
                        # Extract day number from date string
                        parts = date_text.split()
                        if len(parts) >= 3:
                            day = int(parts[2])
                            # Construct date with current year/month
                            current_date = date(week_start.year, week_start.month, day)
                    except:
                        pass

                event['date'] = current_date.isoformat()

                # Extract time
                time_cell = row.find('td', class_='calendar__time')
                if time_cell:
                    time_text = time_cell.get_text(strip=True)
                    event['time'] = time_text if time_text else 'All day'
                else:
                    event['time'] = 'All day'

                # Extract currency
                currency_cell = row.find('td', class_='calendar__currency')
                if currency_cell:
                    event['currency'] = currency_cell.get_text(strip=True)
                else:
                    event['currency'] = 'ALL'

                # Extract impact (volatility)
                impact_cell = row.find('td', class_='calendar__impact')
                if impact_cell:
                    impact_span = impact_cell.find('span')
                    if impact_span:
                        # ForexFactory uses classes like 'icon--ff-impact-red' for high
                        impact_class = impact_span.get('class', [])
                        if 'icon--ff-impact-red' in impact_class or 'high' in str(impact_class):
                            event['impact'] = 'high'
                        elif 'icon--ff-impact-ora' in impact_class or 'medium' in str(impact_class):
                            event['impact'] = 'medium'
                        else:
                            event['impact'] = 'low'
                    else:
                        event['impact'] = 'low'
                else:
                    event['impact'] = 'low'

                # Extract event name
                event_cell = row.find('td', class_='calendar__event')
                if event_cell:
                    event_text = event_cell.get_text(strip=True)
                    event['event'] = event_text
                else:
                    continue  # Skip if no event name

                # Extract forecast
                forecast_cell = row.find('td', class_='calendar__forecast')
                if forecast_cell:
                    forecast = forecast_cell.get_text(strip=True)
                    event['forecast'] = forecast if forecast else None
                else:
                    event['forecast'] = None

                # Extract previous
                previous_cell = row.find('td', class_='calendar__previous')
                if previous_cell:
                    previous = previous_cell.get_text(strip=True)
                    event['previous'] = previous if previous else None
                else:
                    event['previous'] = None

                # Extract actual
                actual_cell = row.find('td', class_='calendar__actual')
                if actual_cell:
                    actual = actual_cell.get_text(strip=True)
                    event['actual'] = actual if actual else None
                else:
                    event['actual'] = None

                # Build event_time (datetime)
                try:
                    if event['time'] != 'All day':
                        # Parse time like "8:30am" or "2:00pm"
                        time_str = event['time'].replace('am', ' AM').replace('pm', ' PM')
                        event_datetime = datetime.strptime(
                            f"{event['date']} {time_str}",
                            '%Y-%m-%d %I:%M %p'
                        )
                    else:
                        # All day event - use noon
                        event_datetime = datetime.combine(current_date, datetime.min.time().replace(hour=12))

                    event['event_time'] = event_datetime
                except:
                    # Fallback to date midnight
                    event['event_time'] = datetime.combine(current_date, datetime.min.time())

                events.append(event)

            except Exception as e:
                print(f"   ⚠️  Parse error for row: {e}")
                continue

        print(f"✅ Successfully parsed {len(events)} events")
        return events

    async def scrape_week(self, target_date: date) -> List[Dict[str, Any]]:
        """
        Scrape ForexFactory for a specific week

        Each week gets a FRESH browser session to bypass Cloudflare bot detection.
        This makes every request appear as "first time" to avoid challenge pages.

        Args:
            target_date: Any date within the target week

        Returns:
            List of events for that week
        """
        print(f"📅 Scraping week of {target_date.isoformat()}")

        # Initialize FRESH browser session for this week (bypass Cloudflare)
        await self.init_browser()
        print("   🔄 Fresh browser session created")

        try:
            # Fetch HTML
            html = await self.fetch_week(target_date)

            if not html:
                print("   ❌ No HTML retrieved")
                return []

            # Parse events
            events = self.parse_html(html, target_date)

            # Publish to NATS/Kafka if publisher available
            if self.publisher and events:
                print(f"   📤 Publishing {len(events)} events to NATS+Kafka...")
                await self.publisher.publish_batch(events, DataType.ECONOMIC_CALENDAR)

            return events

        finally:
            # ALWAYS close browser after this week (critical for Cloudflare bypass)
            await self.close_browser()
            print("   ✅ Browser session closed (ready for next week)")

            # Human-like delay between sessions (2-5 seconds)
            delay = random.uniform(2, 5)
            print(f"   ⏳ Cooling down {delay:.1f}s before next session...")
            await asyncio.sleep(delay)

    async def backfill_historical(self, months_back: int = 120):
        """
        Backfill ForexFactory historical data (week by week)

        Each week uses a FRESH browser session to bypass Cloudflare detection.
        Delays are handled automatically by scrape_week().

        Args:
            months_back: Number of months to backfill (default 120 = 10 years)
        """
        print("=" * 80)
        print("📊 FOREXFACTORY HISTORICAL BACKFILL")
        print("=" * 80)

        today = date.today()
        start_date = today - timedelta(days=months_back * 30)

        print(f"From: {start_date.isoformat()}")
        print(f"To: {today.isoformat()}")

        # Generate week start dates (every 7 days)
        week_dates = []
        current = start_date
        while current <= today:
            week_dates.append(current)
            current += timedelta(days=7)

        print(f"Total weeks: {len(week_dates)}")
        print(f"Strategy: Fresh browser session per week (Cloudflare bypass)")
        print()

        total_events = 0
        successful_weeks = 0

        for i, week_date in enumerate(week_dates, 1):
            print(f"Week {i}/{len(week_dates)}: {week_date.isoformat()}")

            try:
                events = await self.scrape_week(week_date)
                total_events += len(events)

                if len(events) > 0:
                    successful_weeks += 1
                    print(f"   📊 Week success! {len(events)} events | Total: {total_events:,}\n")
                else:
                    print(f"   ⚠️  Week returned 0 events\n")

            except Exception as e:
                print(f"   ❌ Error scraping week: {e}\n")
                continue

        print("=" * 80)
        print(f"✅ Backfill completed!")
        print(f"   Total events: {total_events:,}")
        print(f"   Successful weeks: {successful_weeks}/{len(week_dates)} ({successful_weeks/len(week_dates)*100:.1f}%)")
        print("=" * 80)


# Test function
async def test_forexfactory():
    """Test ForexFactory scraper"""
    scraper = ForexFactoryScraper()

    # Test current week
    print("Testing current week...")
    events = await scraper.scrape_week(date.today())
    print(f"Got {len(events)} events\n")

    # Test historical (2015)
    print("Testing historical (Oct 2015)...")
    events_2015 = await scraper.scrape_week(date(2015, 10, 20))
    print(f"Got {len(events_2015)} events from 2015\n")

    await scraper.close_browser()


if __name__ == '__main__':
    asyncio.run(test_forexfactory())
