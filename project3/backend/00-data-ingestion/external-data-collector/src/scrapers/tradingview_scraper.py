"""
TradingView Economic Calendar Scraper
Simple HTTP API scraper - No browser automation needed!
Supports historical data from 2015+
"""
import requests
import os
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional
import time

# Import DataType for publishing
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from publishers.nats_kafka_publisher import DataType


class TradingViewScraper:
    """
    TradingView Economic Calendar API scraper

    API Endpoint: https://economic-calendar.tradingview.com/events
    - No Cloudflare protection
    - No browser automation needed
    - Simple HTTP requests with proper headers
    - Returns clean JSON data
    """

    def __init__(self, db_connection_string: str = None, publisher=None):
        self.api_url = "https://economic-calendar.tradingview.com/events"
        self.db_connection_string = db_connection_string
        self.publisher = publisher

        # Disable WARP proxy for TradingView (not needed)
        self.session = requests.Session()
        self.session.trust_env = False  # Ignore HTTP_PROXY env vars

        print("✅ TradingView scraper initialized (simple HTTP API)")

    def _get_headers(self) -> Dict[str, str]:
        """Get proper headers for TradingView API"""
        return {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Referer': 'https://www.tradingview.com/economic-calendar/',
            'Origin': 'https://www.tradingview.com',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-site',
            'sec-ch-ua': '"Not_A Brand";v="8", "Chromium";v="120"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"'
        }

    def fetch_events(self, from_date: date, to_date: date) -> List[Dict[str, Any]]:
        """
        Fetch events from TradingView API for date range

        Args:
            from_date: Start date (inclusive)
            to_date: End date (inclusive)

        Returns:
            List of events
        """
        params = {
            'from': from_date.isoformat(),
            'to': to_date.isoformat()
            # No country filter - get all countries
            # No importance filter - get all levels
        }

        print(f"   📡 Fetching: {from_date} to {to_date}")

        try:
            response = self.session.get(
                self.api_url,
                params=params,
                headers=self._get_headers(),
                timeout=15
            )

            if response.status_code == 200:
                data = response.json()
                events = data.get('result', [])
                print(f"   ✅ Received {len(events)} events")
                return events
            else:
                print(f"   ❌ HTTP {response.status_code}")
                return []

        except Exception as e:
            print(f"   ❌ Error fetching events: {e}")
            return []

    def parse_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse TradingView event to ClickHouse-compatible format

        Schema expected by ClickHouse (external_economic_calendar):
        - event_time: DateTime64(3, 'UTC')
        - currency: String
        - event_name: String
        - impact: Enum8('low' = 1, 'medium' = 2, 'high' = 3)
        - forecast: Nullable(String)
        - previous: Nullable(String)
        - actual: Nullable(String)
        - scraped_at: DateTime64(3, 'UTC')
        """
        # Extract timestamp (UTC)
        event_time_str = event.get('date', '')
        try:
            # Parse ISO format: 2015-01-01T00:00:00.000Z
            event_time = datetime.fromisoformat(event_time_str.replace('Z', '+00:00'))
        except:
            event_time = datetime.utcnow()

        # Map importance (-1, 0, 1, 2, 3) to impact levels (low/medium/high)
        importance_raw = event.get('importance', 0)
        if importance_raw <= 0:
            impact = 'low'
        elif importance_raw == 1:
            impact = 'medium'
        else:  # 2, 3
            impact = 'high'

        # Convert country code to currency (if available, else use country)
        currency = event.get('currency', event.get('country', 'ALL'))

        # Convert values to strings (ClickHouse expects String for forecast/actual/previous)
        actual = event.get('actual')
        forecast = event.get('forecast')
        previous = event.get('previous')

        # Build ClickHouse-compatible event
        parsed = {
            'event_time': event_time.isoformat(),  # Will be converted to DateTime64
            'currency': currency,
            'event_name': event.get('title', 'Unknown Event'),
            'impact': impact,
            'actual': str(actual) if actual is not None else None,
            'forecast': str(forecast) if forecast is not None else None,
            'previous': str(previous) if previous is not None else None,
            'scraped_at': datetime.utcnow().isoformat()
        }

        return parsed

    def scrape_date_range(self, from_date: date, to_date: date) -> List[Dict[str, Any]]:
        """
        Scrape events for date range

        Args:
            from_date: Start date
            to_date: End date

        Returns:
            List of parsed events
        """
        print(f"📅 Scraping TradingView: {from_date} to {to_date}")

        # Add timezone buffer (1 day before/after) to catch all events
        buffered_from = from_date - timedelta(days=1)
        buffered_to = to_date + timedelta(days=1)

        # Fetch raw events
        raw_events = self.fetch_events(buffered_from, buffered_to)

        if not raw_events:
            print("   ⚠️  No events received")
            return []

        # Parse events
        parsed_events = []
        for raw_event in raw_events:
            try:
                parsed = self.parse_event(raw_event)

                # Filter to actual date range (after timezone buffer)
                event_date = datetime.fromisoformat(parsed['event_time']).date()
                if from_date <= event_date <= to_date:
                    parsed_events.append(parsed)
            except Exception as e:
                print(f"   ⚠️  Error parsing event: {e}")
                import traceback
                traceback.print_exc()
                continue

        print(f"✅ Successfully parsed {len(parsed_events)} events")

        # Note: Publishing will be handled by main.py after scraping
        # (main.py will call publisher separately in async context)

        return parsed_events

    def backfill_historical(self, start_date: date, end_date: date = None, chunk_days: int = 30):
        """
        Backfill historical data by chunks

        Args:
            start_date: Start date for backfill (e.g., date(2015, 1, 1))
            end_date: End date (default: today)
            chunk_days: Days per request (default: 30)
        """
        if end_date is None:
            end_date = date.today()

        print("=" * 80)
        print("📊 TRADINGVIEW HISTORICAL BACKFILL")
        print("=" * 80)
        print(f"From: {start_date}")
        print(f"To: {end_date}")
        print(f"Chunk Size: {chunk_days} days")
        print()

        total_events = 0
        current_start = start_date
        chunk_num = 0

        while current_start <= end_date:
            chunk_num += 1
            current_end = min(current_start + timedelta(days=chunk_days - 1), end_date)

            print(f"Chunk {chunk_num}: {current_start} to {current_end}")

            try:
                events = self.scrape_date_range(current_start, current_end)
                total_events += len(events)

                print(f"   📊 Chunk success! {len(events)} events | Total: {total_events:,}\n")

                # Human-like delay between chunks
                delay = 1.0  # TradingView API is more lenient
                time.sleep(delay)

            except Exception as e:
                print(f"   ❌ Error in chunk: {e}\n")

            # Move to next chunk
            current_start = current_end + timedelta(days=1)

        print("=" * 80)
        print(f"✅ Backfill completed!")
        print(f"   Total events: {total_events:,}")
        print(f"   Chunks processed: {chunk_num}")
        print("=" * 80)


# Test function
async def test_tradingview():
    """Test TradingView scraper"""
    scraper = TradingViewScraper()

    # Test 1: Single day
    print("\n🧪 Test 1: January 1, 2015")
    events = scraper.scrape_date_range(date(2015, 1, 1), date(2015, 1, 1))
    print(f"Events: {len(events)}")

    # Test 2: One week
    print("\n🧪 Test 2: First week of January 2015")
    events = scraper.scrape_date_range(date(2015, 1, 1), date(2015, 1, 7))
    print(f"Events: {len(events)}")

    # Test 3: One month
    print("\n🧪 Test 3: December 2015")
    events = scraper.scrape_date_range(date(2015, 12, 1), date(2015, 12, 31))
    print(f"Events: {len(events)}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_tradingview())
