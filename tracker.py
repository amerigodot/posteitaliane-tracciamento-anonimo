import asyncio
import json
import logging
import random
import datetime
from typing import Dict, Optional, List
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, TimeoutError
from fake_useragent import UserAgent

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class PosteTracker:
    def __init__(self, config_path: str = "config.json", use_tor: bool = False):
        self.config = self._load_config(config_path)
        self.use_tor = use_tor
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    def _load_config(self, path: str) -> Dict:
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            raise

    async def start(self):
        """Initializes the browser session."""
        playwright = await async_playwright().start()
        
        launch_args = {
            "headless": True, # Set to False for debugging
        }

        # Configure proxy for Tor if enabled
        if self.use_tor:
            proxy_settings = {
                "server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")
            }
            launch_args["proxy"] = proxy_settings
            logger.info("Tor proxy enabled.")

        self.browser = await playwright.firefox.launch(**launch_args)
        
        # Privacy: Randomize User Agent
        try:
            ua = UserAgent()
            user_agent = ua.random
        except Exception:
            user_agent = self.config.get("user_agent_fallback", "Mozilla/5.0")
            logger.warning("Could not generate random UA, using fallback.")

        # Privacy: Randomize Viewport slightly to avoid exact resolution fingerprinting
        width = random.randint(1024, 1920)
        height = random.randint(768, 1080)

        self.context = await self.browser.new_context(
            user_agent=user_agent,
            viewport={"width": width, "height": height},
            ignore_https_errors=True,
            device_scale_factor=random.choice([1, 1.25, 1.5, 2])
        )
        self.page = await self.context.new_page()

    async def stop(self):
        """Closes the browser session."""
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()

    async def track_parcel(self, tracking_code: str) -> Dict:
        """
        Navigates to the tracking page and extracts status.
        """
        if not self.page:
            await self.start()

        url = self.config["url"]
        selectors = self.config["selectors"]
        
        results = {
            "success": False,
            "data": [], 
            "message": "",
            "retrieval_date": None
        }

        try:
            logger.info(f"Navigating to {url}...")
            await self.page.goto(url, timeout=self.config["timeouts"]["navigation"])
            
            # Mimic human delay
            await asyncio.sleep(random.uniform(1, 3))

            # Handle Cookie Banner (if present)
            cookie_selector = selectors.get("cookie_accept")
            if cookie_selector:
                try:
                    # Short timeout check for banner (2s is enough usually)
                    logger.info("Checking for cookie banner...")
                    await self.page.wait_for_selector(cookie_selector, state="visible", timeout=2000)
                    logger.info("Cookie banner found. Clicking reject/accept...")
                    await self.page.click(cookie_selector)
                    await asyncio.sleep(1) # Wait for potential banner fade/reload
                except TimeoutError:
                    logger.info("No cookie banner detected (continuing).")
                except Exception as e:
                    logger.warning(f"Note: Cookie interaction skipped: {e}")

            # Input field - Retry logic
            logger.info("Entering tracking code...")
            input_selector = selectors["input_field"]
            
            # Ensure input is ready
            await self.page.wait_for_selector(input_selector, state="visible", timeout=10000)
            
            # Aggressive Input Entry
            await self.page.click(input_selector)
            await self.page.fill(input_selector, "") # Clear first
            await self.page.type(input_selector, tracking_code, delay=150) # Slower typing
            await self.page.keyboard.press("Enter") # Natural submission
            
            # Wait a moment to see if it sticks or submits
            await asyncio.sleep(1)
            
            # Verify input value
            final_val = await self.page.input_value(input_selector)
            logger.info(f"Input value before search click: '{final_val}'")
            
            if not final_val:
                 logger.warning("Input field cleared itself. Re-forcing value...")
                 await self.page.fill(input_selector, tracking_code)
                 await self.page.keyboard.press("Enter")
            
            # Search button (Click as backup to Enter)
            logger.info("Clicking search (backup)...")
            button_selector = selectors["search_button"]
            
            # Check if button is enabled/visible
            if await self.page.is_visible(button_selector):
                await self.page.click(button_selector)
            else:
                logger.warning("Search button not visible, relying on Enter key.")

            # Wait for results or error
            # We wait for either the result container OR an error message
            logger.info("Waiting for results...")
            
            try:
                # Use a race condition check if possible, or just wait for one or the other
                # Here we wait for the result container first
                await self.page.wait_for_selector(
                    selectors["result_container"], 
                    timeout=10000 
                )
                
                # Scrape results
                # This part depends highly on the actual DOM structure.
                # Assuming 'result_container' contains text or list items.
                parsed_data = await self._scrape_results(selectors["result_container"])
                results["success"] = True
                results["data"] = parsed_data
                results["retrieval_date"] = datetime.date.today().strftime("%Y-%m-%d")

            except TimeoutError:
                # Check for error message
                if await self.page.is_visible(selectors["error_message"]):
                    error_text = await self.page.inner_text(selectors["error_message"])
                    results["message"] = f"Site returned error: {error_text}"
                else:
                    results["message"] = "Timeout waiting for results. Structure might have changed."
                    # Capture screenshot for debugging
                    await self.page.screenshot(path="debug_screenshot.png")
                    logger.info("Saved debug_screenshot.png")

        except Exception as e:
            logger.error(f"Error during tracking: {e}")
            results["message"] = str(e)
        
        finally:
            await self.stop()

        return results

    async def _scrape_results(self, container_selector: str) -> List[str]:
        """
        Scrapes detailed shipment history from the vertical timeline.
        """
        selectors = self.config["selectors"]
        data = []
        
        # Try to find the detailed history container
        history_container = await self.page.query_selector(selectors.get("history_container", "ol.steps-vertical"))
        
        if history_container:
            logger.info("Found detailed history timeline.")
            rows = await history_container.query_selector_all(selectors.get("history_row", "li"))
            
            for row in rows:
                item = {}
                
                # Extract Status
                status_el = await row.query_selector(selectors.get("status", ".step-desc"))
                if status_el:
                    item["status"] = (await status_el.inner_text()).strip().replace('\n', ' ')
                
                # Extract Date/Time
                date_el = await row.query_selector(selectors.get("date", ".step-detail"))
                if date_el:
                    raw_date = (await date_el.inner_text()).strip()
                    item["date"] = raw_date
                
                # Extract Location
                loc_el = await row.query_selector(selectors.get("location", ".location"))
                if loc_el:
                    item["location"] = (await loc_el.inner_text()).strip()
                
                if item:
                    # Format as a string for the CLI table
                    entry = f"{item.get('date', 'Unknown Date')} | {item.get('status', 'Unknown Status')}"
                    if "location" in item:
                        entry += f" | {item['location']}"
                    data.append(entry)
                    
        # Fallback to simple container text if complex scraping fails
        if not data:
            logger.info("Detailed history not found, falling back to simple text extraction.")
            elements = await self.page.query_selector_all(container_selector)
            for el in elements:
                text = await el.inner_text()
                if text.strip():
                    data.append(text.strip())
                    
        return data


class InPostTracker:
    def __init__(self, config_path: str = "config.json", use_tor: bool = False):
        self.config = self._load_config(config_path)
        self.use_tor = use_tor
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    def _load_config(self, path: str) -> Dict:
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            raise

    async def start(self):
        """Initializes the browser session."""
        playwright = await async_playwright().start()
        
        launch_args = {
            "headless": True,
        }

        # Configure proxy for Tor if enabled
        if self.use_tor:
            proxy_settings = {
                "server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")
            }
            launch_args["proxy"] = proxy_settings
            logger.info("Tor proxy enabled for InPost.")

        self.browser = await playwright.firefox.launch(**launch_args)
        
        # Privacy: Randomize User Agent
        try:
            ua = UserAgent()
            user_agent = ua.random
        except Exception:
            user_agent = self.config.get("user_agent_fallback", "Mozilla/5.0")
            logger.warning("Could not generate random UA, using fallback.")

        # Privacy: Randomize Viewport slightly
        width = random.randint(1024, 1920)
        height = random.randint(768, 1080)

        self.context = await self.browser.new_context(
            user_agent=user_agent,
            viewport={"width": width, "height": height},
            ignore_https_errors=True,
            device_scale_factor=random.choice([1, 1.25, 1.5, 2])
        )

    async def stop(self):
        """Closes the browser session."""
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()

    async def track_parcel(self, tracking_code: str) -> Dict:
        """
        Retrieves status using the public InPost API.
        """
        if not self.context:
            await self.start()

        base_url = self.config.get("inpost_url", "https://api-shipx-it.easypack24.net/v1/tracking")
        url = f"{base_url}/{tracking_code.strip()}"
        
        results = {
            "success": False,
            "data": [], 
            "message": "",
            "retrieval_date": None
        }

        try:
            logger.info(f"Retrieving InPost tracking data from {url}...")
            response = await self.context.request.get(url)
            
            # If 404 (not found in Italy), try the Polish fallback URL just in case
            if response.status == 404:
                fallback_base = self.config.get("inpost_fallback_url", "https://api-shipx-pl.easypack24.net/v1/tracking")
                fallback_url = f"{fallback_base}/{tracking_code.strip()}"
                logger.info(f"Parcel not found in Italy. Trying Polish fallback: {fallback_url}...")
                response = await self.context.request.get(fallback_url)

            if response.status == 200:
                body = await response.json()
                results["success"] = True
                results["data"] = self._parse_inpost_data(body)
                results["retrieval_date"] = datetime.date.today().strftime("%Y-%m-%d")
            else:
                try:
                    err_json = await response.json()
                    err_msg = err_json.get("message", f"HTTP Status {response.status}")
                except Exception:
                    err_msg = f"HTTP Status {response.status}"
                results["message"] = err_msg

        except Exception as e:
            logger.error(f"Error during InPost tracking: {e}")
            results["message"] = str(e)
        finally:
            await self.stop()

        return results

    def _parse_inpost_data(self, data: Dict) -> List[str]:
        parsed = []
        
        # Support both 'events' and 'tracking_details' arrays
        events = data.get("events") or data.get("tracking_details") or []
        
        for event in events:
            # Extract date
            date_str = event.get("date") or event.get("datetime") or event.get("created_at") or "Unknown Date"
            # Format date for cleaner display if it's long ISO string
            # e.g., '2026-07-20T10:00:00Z' -> '2026-07-20 10:00:00'
            if "T" in date_str:
                try:
                    dt = datetime.datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                    date_str = dt.strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
            
            # Extract status/description
            status = event.get("status") or event.get("eventDescription") or event.get("name") or "Unknown Status"
            
            # Extract location/agency/office
            location = event.get("agency") or event.get("location") or event.get("office") or ""
            
            entry = f"{date_str} | {status}"
            if location:
                entry += f" | {location}"
            parsed.append(entry)
            
        if not parsed:
            # If no history events, return current status as a single line
            curr_status = data.get("status", "Unknown Status")
            updated = data.get("updated_at") or data.get("created_at") or ""
            entry = f"Current Status: {curr_status}"
            if updated:
                entry = f"{updated} | {entry}"
            parsed.append(entry)
            
        return parsed


if __name__ == "__main__":
    # verification run
    tracker = PosteTracker()
    # Mock run won't work without internet, but code is valid.

