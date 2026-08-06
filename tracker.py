import os
import sys
import asyncio
import json
import logging
import random
import datetime
from typing import Dict, Optional, List, Any
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, TimeoutError
from fake_useragent import UserAgent

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class ErrorCategory:
    NETWORK_ERROR = "NETWORK_ERROR"
    TOR_OFFLINE = "TOR_OFFLINE"
    TOR_BLOCKAGE = "TOR_BLOCKAGE"
    UNRECOGNIZED_CODE = "UNRECOGNIZED_CODE"
    SHIPMENT_NOT_FOUND = "SHIPMENT_NOT_FOUND"
    CARRIER_SERVER_ERROR = "CARRIER_SERVER_ERROR"
    UNKNOWN = "UNKNOWN_ERROR"

def classify_error(exception: Optional[Exception] = None, status_code: Optional[int] = None, response_text: str = "", use_tor: bool = False) -> tuple[str, str]:
    text_lower = (response_text or "").lower()
    exc_str = str(exception or "").lower()

    # 1. Tor Offline / Service Not Running
    if use_tor:
        tor_offline_triggers = [
            "econnrefused", "connection refused", "refused",
            "proxy_connection_failed", "proxy connection failed",
            "net::err_proxy_connection_failed", "err_proxy_connection_failed"
        ]
        is_port_refused = ("127.0.0.1" in exc_str or "localhost" in exc_str) and ("9050" in exc_str or "9150" in exc_str)
        if any(k in exc_str for k in tor_offline_triggers) or is_port_refused:
            return (
                ErrorCategory.TOR_OFFLINE,
                "Tor SOCKS5 service is offline or not running on port 9050/9150.\n"
                "• Windows/Linux/macOS: Open Tor Browser or start `tor` service.\n"
                "• macOS only: Run `brew install tor && brew services start tor` in Terminal.\n"
                "Or uncheck 'Route via Tor' (warning: privacy at risk) to run queries directly."
            )

        tor_exc_keywords = ["proxy", "socks", "connection", "tunnel", "timeout", "net::err", "reset", "closed", "empty_response"]
        if status_code in (403, 429) or any(k in text_lower for k in ["cloudflare", "just a moment", "turnstile", "challenge", "access denied", "blocked"]) or any(k in exc_str for k in tor_exc_keywords):
            return (
                ErrorCategory.TOR_BLOCKAGE,
                "Request blocked, dropped, or timed out over Tor network. Carrier firewall may be blocking Tor exit node IPs. Try rotating Tor circuit (new identity) or disabling --tor."
            )

    # Direct Cloudflare/403 block even without Tor
    if status_code in (403, 429) or any(k in text_lower for k in ["cloudflare", "just a moment", "turnstile", "challenge", "access denied", "blocked"]):
        return (
            ErrorCategory.TOR_BLOCKAGE,
            "Request blocked by carrier security system (HTTP 403 / Cloudflare Challenge)."
        )

    # 2. Network Issue / Timeouts / Connection Errors (Direct / non-Tor)
    if any(k in exc_str for k in ["timeout", "nameresolution", "connection refused", "econnrefused", "refused", "net::err"]):
        return (
            ErrorCategory.NETWORK_ERROR,
            f"Network connection failed or timed out: {exception}"
        )

    # 3. Unrecognized Code / Invalid Format / Bad Request (400)
    invalid_keywords = ["codice inserito non è valido", "non è valido", "invalid tracking number", "invalid_code", "formato errato", "codice inserito non e' valido", "bad request"]
    if status_code == 400 or any(k in text_lower for k in invalid_keywords):
        return (
            ErrorCategory.UNRECOGNIZED_CODE,
            "The tracking code format or request parameter was rejected as invalid by the carrier (HTTP 400 Bad Request)."
        )

    # 4. Shipment Not Found / 404
    not_found_keywords = ["non trovata", "tis0564", "non sono stati trovati risultati", "not_found", "shipment not found", "non esiste", "exceptiontext"]
    if status_code == 404 or any(k in text_lower for k in not_found_keywords):
        return (
            ErrorCategory.SHIPMENT_NOT_FOUND,
            "Shipment not found (404). The package has not been registered or scanned by the carrier yet."
        )

    # 5. Carrier Server Error (5xx)
    if status_code and status_code >= 500:
        return (
            ErrorCategory.CARRIER_SERVER_ERROR,
            f"Carrier server error (HTTP {status_code}). Temporary carrier outage, try again later."
        )

    msg = response_text.strip() if response_text and len(response_text.strip()) < 150 else (str(exception) if exception else f"HTTP Status {status_code}")
    return (ErrorCategory.UNKNOWN, f"Carrier query failed: {msg}")


async def verify_tor_connection(context: BrowserContext, proxy_url: str = "socks5://127.0.0.1:9050") -> tuple[bool, str, str]:
    """
    Pre-flight check: Verifies that traffic is actively routed through Tor before carrier queries.
    Returns (is_verified, exit_ip, status_message).
    """
    try:
        res = await context.request.get("https://check.torproject.org/api/ip", timeout=7000)
        if res.status == 200:
            data = await res.json()
            ip = data.get("IP", "Unknown")
            is_tor = data.get("IsTor", False)
            if is_tor:
                return (True, ip, f"Tor Connection VERIFIED! Exit Node IP: {ip}")
            else:
                return (False, ip, f"SOCKS5 Proxy active ({ip}) but Tor Project reports IsTor=False.")
    except Exception as e:
        return (False, "", f"Tor SOCKS5 proxy at {proxy_url} is unreachable or offline: {e}")

    return (False, "", f"Unable to verify Tor status via SOCKS5 proxy at {proxy_url}")


DEFAULT_CONFIG = {
    "url": "https://www.poste.it/cerca/index.html",
    "selectors": {
        "input_field": "input#search",
        "search_button": "button[title='Avvia la ricerca'], button.btn-cta",
        "result_container": "div.state-content, div.col-sm-9.mb-3, h2.text-left, .stato-spedizione",
        "error_message": ".error-message, .alert-danger",
        "cookie_accept": "#onetrust-reject-all-handler, button:has-text('Non accetto')",
        "history_container": "ol.steps-vertical",
        "history_row": "li.timeline-item, li",
        "date": ".step-detail, .date",
        "status": ".step-desc, .status",
        "location": ".step-content-wrap a, .location"
    },
    "timeouts": {
        "navigation": 30000,
        "selector": 5000
    },
    "tor_proxy": "socks5://127.0.0.1:9050",
    "user_agent_fallback": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "inpost_url": "https://api-shipx-it.easypack24.net/v1/tracking",
    "inpost_fallback_url": "https://api-shipx-pl.easypack24.net/v1/tracking",
    "brt_url": "https://vas.brt.it/vas/sped_det_show.hsm?chisono",
    "brt_fallback_url": "https://vas.brt.it/vas/sped_det_show.hsm?nspediz",
    "gls_url": "https://gls-group.com/app/service/open/rest/IT/it/rstt030",
    "gls_fallback_url": "https://gls-group.com/app/service/open/rest/GROUP/en/rstt028"
}

def resolve_config(path: str = "config.json") -> Dict:
    meipass = getattr(sys, '_MEIPASS', '')
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    file_dir = os.path.dirname(os.path.abspath(__file__))
    
    candidate_paths = [
        path,
        os.path.join(meipass, path),
        os.path.join(meipass, "_internal", path),
        os.path.join(exe_dir, path),
        os.path.join(exe_dir, "_internal", path),
        os.path.join(file_dir, path),
        os.path.join(os.getcwd(), path)
    ]
    
    for cpath in candidate_paths:
        if cpath and os.path.exists(cpath):
            try:
                with open(cpath, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to read config from {cpath}: {e}")
    
    logger.info("Using embedded default configuration.")
    return DEFAULT_CONFIG


class PosteTracker:
    def __init__(self, config_path: str = "config.json", use_tor: bool = False):
        self.config = self._load_config(config_path)
        self.use_tor = use_tor
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    def _load_config(self, path: str) -> Dict:
        return resolve_config(path)

    async def start(self):
        """Initializes the browser session."""
        self.playwright = await async_playwright().start()
        
        launch_args = {
            "headless": True, # Set to False for debugging
        }
        context_args = {}

        # Configure proxy for Tor if enabled
        if self.use_tor:
            proxy_settings = {
                "server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")
            }
            launch_args["proxy"] = proxy_settings
            context_args["proxy"] = proxy_settings
            logger.info(f"Tor SOCKS5 proxy ACTIVE: {proxy_settings['server']}")

        self.browser = await self.playwright.firefox.launch(**launch_args)
        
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

        context_args.update({
            "user_agent": user_agent,
            "viewport": {"width": width, "height": height},
            "ignore_https_errors": True,
            "device_scale_factor": random.choice([1, 1.25, 1.5, 2])
        })

        self.context = await self.browser.new_context(**context_args)
        self.page = await self.context.new_page()

        if self.use_tor:
            verified, exit_ip, check_msg = await verify_tor_connection(self.context, self.config.get("tor_proxy", "socks5://127.0.0.1:9050"))
            if verified:
                logger.info(f"✓ {check_msg}")
            else:
                logger.warning(f"⚠ Tor Pre-Flight Warning: {check_msg}")

    async def stop(self):
        """Closes the browser session and terminates Playwright driver process."""
        if self.page:
            try: await self.page.close()
            except Exception: pass
            self.page = None
        if self.context:
            try: await self.context.close()
            except Exception: pass
            self.context = None
        if self.browser:
            try: await self.browser.close()
            except Exception: pass
            self.browser = None
        if self.playwright:
            try: await self.playwright.stop()
            except Exception: pass
            self.playwright = None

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
                joined_text = "\n".join(parsed_data)
                cat, msg = classify_error(response_text=joined_text, use_tor=self.use_tor)
                if cat in (ErrorCategory.UNRECOGNIZED_CODE, ErrorCategory.SHIPMENT_NOT_FOUND):
                    results["error_type"] = cat
                    results["message"] = msg
                else:
                    results["success"] = True
                    results["data"] = parsed_data
                    results["retrieval_date"] = datetime.date.today().strftime("%Y-%m-%d")

            except TimeoutError as te:
                if await self.page.is_visible(selectors["error_message"]):
                    error_text = await self.page.inner_text(selectors["error_message"])
                    cat, msg = classify_error(response_text=error_text, use_tor=self.use_tor)
                    results["error_type"] = cat
                    results["message"] = msg
                else:
                    cat, msg = classify_error(exception=te, use_tor=self.use_tor)
                    results["error_type"] = cat
                    results["message"] = msg
                    await self.page.screenshot(path="debug_screenshot.png")
                    logger.info("Saved debug_screenshot.png")

        except Exception as e:
            logger.error(f"Error during tracking: {e}")
            cat, msg = classify_error(exception=e, use_tor=self.use_tor)
            results["error_type"] = cat
            results["message"] = msg
        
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
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    def _load_config(self, path: str) -> Dict:
        return resolve_config(path)

    async def start(self):
        """Initializes the browser session."""
        self.playwright = await async_playwright().start()
        
        launch_args = {
            "headless": True,
        }
        context_args = {}

        # Configure proxy for Tor if enabled
        if self.use_tor:
            proxy_settings = {
                "server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")
            }
            launch_args["proxy"] = proxy_settings
            context_args["proxy"] = proxy_settings
            logger.info(f"Tor SOCKS5 proxy ACTIVE for InPost: {proxy_settings['server']}")

        self.browser = await self.playwright.firefox.launch(**launch_args)
        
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

        context_args.update({
            "user_agent": user_agent,
            "viewport": {"width": width, "height": height},
            "ignore_https_errors": True,
            "device_scale_factor": random.choice([1, 1.25, 1.5, 2])
        })

        self.context = await self.browser.new_context(**context_args)

        if self.use_tor:
            verified, exit_ip, check_msg = await verify_tor_connection(self.context, self.config.get("tor_proxy", "socks5://127.0.0.1:9050"))
            if verified:
                logger.info(f"✓ {check_msg}")
            else:
                logger.warning(f"⚠ Tor Pre-Flight Warning: {check_msg}")

    async def stop(self):
        """Closes the browser session and terminates Playwright driver process."""
        if self.context:
            try: await self.context.close()
            except Exception: pass
            self.context = None
        if self.browser:
            try: await self.browser.close()
            except Exception: pass
            self.browser = None
        if self.playwright:
            try: await self.playwright.stop()
            except Exception: pass
            self.playwright = None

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
                resp_text = await response.text()
                cat, msg = classify_error(status_code=response.status, response_text=resp_text, use_tor=self.use_tor)
                results["error_type"] = cat
                results["message"] = msg

        except Exception as e:
            logger.error(f"Error during InPost tracking: {e}")
            cat, msg = classify_error(exception=e, use_tor=self.use_tor)
            results["error_type"] = cat
            results["message"] = msg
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


class BRTTracker:
    def __init__(self, config_path: str = "config.json", use_tor: bool = False):
        self.config = self._load_config(config_path)
        self.use_tor = use_tor
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    def _load_config(self, path: str) -> Dict:
        return resolve_config(path)

    async def start(self):
        """Initializes the browser session."""
        self.playwright = await async_playwright().start()
        
        launch_args = {
            "headless": True,
        }
        context_args = {}

        if self.use_tor:
            proxy_settings = {
                "server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")
            }
            launch_args["proxy"] = proxy_settings
            context_args["proxy"] = proxy_settings
            logger.info(f"Tor SOCKS5 proxy ACTIVE for BRT: {proxy_settings['server']}")

        self.browser = await self.playwright.firefox.launch(**launch_args)
        
        try:
            ua = UserAgent()
            user_agent = ua.random
        except Exception:
            user_agent = self.config.get("user_agent_fallback", "Mozilla/5.0")

        width = random.randint(1024, 1920)
        height = random.randint(768, 1080)

        context_args.update({
            "user_agent": user_agent,
            "viewport": {"width": width, "height": height},
            "ignore_https_errors": True,
            "device_scale_factor": random.choice([1, 1.25, 1.5, 2])
        })

        self.context = await self.browser.new_context(**context_args)

        if self.use_tor:
            verified, exit_ip, check_msg = await verify_tor_connection(self.context, self.config.get("tor_proxy", "socks5://127.0.0.1:9050"))
            if verified:
                logger.info(f"✓ {check_msg}")
            else:
                logger.warning(f"⚠ Tor Pre-Flight Warning: {check_msg}")

    async def stop(self):
        """Closes the browser session and terminates Playwright driver process."""
        if self.context:
            try: await self.context.close()
            except Exception: pass
            self.context = None
        if self.browser:
            try: await self.browser.close()
            except Exception: pass
            self.browser = None
        if self.playwright:
            try: await self.playwright.stop()
            except Exception: pass
            self.playwright = None

    async def track_parcel(self, tracking_code: str) -> Dict:
        """
        Retrieves status from BRT tracking endpoint (using chisono with nspediz fallback).
        """
        if not self.context:
            await self.start()

        base_url = self.config.get("brt_url", "https://vas.brt.it/vas/sped_det_show.hsm?chisono")
        url = f"{base_url}={tracking_code.strip()}"
        
        results = {
            "success": False,
            "data": [], 
            "message": "",
            "retrieval_date": None
        }

        try:
            logger.info(f"Retrieving BRT tracking data from {url}...")
            response = None
            try:
                response = await self.context.request.get(url, timeout=15000)
            except Exception as e:
                logger.warning(f"BRT chisono request failed: {e}. Trying fallback nspediz parameter...")

            # If chisono request failed or returned non-200, try fallback parameter nspediz
            if not response or response.status != 200:
                fallback_base = self.config.get("brt_fallback_url", "https://vas.brt.it/vas/sped_det_show.hsm?nspediz")
                fallback_url = f"{fallback_base}={tracking_code.strip()}"
                logger.info(f"Trying BRT fallback URL: {fallback_url}...")
                response = await self.context.request.get(fallback_url, timeout=15000)
            
            if response and response.status == 200:
                html_text = await response.text()
                
                cat, msg = classify_error(status_code=200, response_text=html_text, use_tor=self.use_tor)
                if cat in (ErrorCategory.SHIPMENT_NOT_FOUND, ErrorCategory.UNRECOGNIZED_CODE, ErrorCategory.TOR_BLOCKAGE):
                    results["error_type"] = cat
                    results["message"] = msg
                else:
                    parsed_data = self._parse_brt_html(html_text)
                    if parsed_data:
                        results["success"] = True
                        results["data"] = parsed_data
                        results["retrieval_date"] = datetime.date.today().strftime("%Y-%m-%d")
                    else:
                        cat, msg = classify_error(status_code=200, response_text=html_text, use_tor=self.use_tor)
                        results["error_type"] = cat
                        results["message"] = msg
            else:
                status_code = response.status if response else None
                cat, msg = classify_error(status_code=status_code, use_tor=self.use_tor)
                results["error_type"] = cat
                results["message"] = msg

        except Exception as e:
            logger.error(f"Error during BRT tracking: {e}")
            cat, msg = classify_error(exception=e, use_tor=self.use_tor)
            results["error_type"] = cat
            results["message"] = msg
        finally:
            await self.stop()

        return results

    def _parse_brt_html(self, html_text: str) -> List[str]:
        import re
        import html
        parsed = []
        
        clean_html = html.unescape(html_text)
        tables = re.findall(r'<table[^>]*>(.*?)</table>', clean_html, re.IGNORECASE | re.DOTALL)
        
        route_sender = ""
        route_dest = ""
        ship_no = ""
        
        for t in tables:
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.IGNORECASE | re.DOTALL)
            for r in rows:
                cells = re.findall(r'<td[^>]*>(.*?)</td>', r, re.IGNORECASE | re.DOTALL)
                clean_cells = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', c)).strip() for c in cells if c.strip()]
                
                if len(clean_cells) == 2:
                    k, v = clean_cells[0].lower().strip(), clean_cells[1].strip()
                    if k == "n. spedizione":
                        ship_no = v
                    elif k == "mittente":
                        route_sender = v
                    elif k in ("filiale di arrivo", "destinatario") and v:
                        route_dest = v
                elif len(clean_cells) in (3, 4):
                    if re.match(r'\d{2}\.\d{2}\.\d{4}', clean_cells[0]):
                        if len(clean_cells) == 4:
                            date_str = f"{clean_cells[0]} {clean_cells[1]}"
                            branch = clean_cells[2]
                            status = clean_cells[3]
                        else:
                            date_str = clean_cells[0]
                            branch = clean_cells[1]
                            status = clean_cells[2]
                        parsed.append(f"{date_str} | {status} | {branch}")

        if route_sender or route_dest:
            hdr = f"Route: {route_sender or 'N/A'} -> {route_dest or 'N/A'}"
            if ship_no:
                hdr += f" (Shipment No: {ship_no})"
            parsed.insert(0, hdr)

        return parsed


class GLSTracker:
    def __init__(self, config_path: str = "config.json", use_tor: bool = False):
        self.config = self._load_config(config_path)
        self.use_tor = use_tor
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    def _load_config(self, path: str) -> Dict:
        return resolve_config(path)

    async def start(self):
        """Initializes the browser session."""
        self.playwright = await async_playwright().start()
        
        launch_args = {
            "headless": True,
        }
        context_args = {}

        if self.use_tor:
            proxy_settings = {
                "server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")
            }
            launch_args["proxy"] = proxy_settings
            context_args["proxy"] = proxy_settings
            logger.info(f"Tor SOCKS5 proxy ACTIVE for GLS: {proxy_settings['server']}")

        self.browser = await self.playwright.firefox.launch(**launch_args)
        
        try:
            ua = UserAgent()
            user_agent = ua.random
        except Exception:
            user_agent = self.config.get("user_agent_fallback", "Mozilla/5.0")

        width = random.randint(1024, 1920)
        height = random.randint(768, 1080)

        context_args.update({
            "user_agent": user_agent,
            "viewport": {"width": width, "height": height},
            "ignore_https_errors": True,
            "device_scale_factor": random.choice([1, 1.25, 1.5, 2])
        })

        self.context = await self.browser.new_context(**context_args)

        if self.use_tor:
            verified, exit_ip, check_msg = await verify_tor_connection(self.context, self.config.get("tor_proxy", "socks5://127.0.0.1:9050"))
            if verified:
                logger.info(f"✓ {check_msg}")
            else:
                logger.warning(f"⚠ Tor Pre-Flight Warning: {check_msg}")

    async def stop(self):
        """Closes the browser session and terminates Playwright driver process."""
        if self.context:
            try: await self.context.close()
            except Exception: pass
            self.context = None
        if self.browser:
            try: await self.browser.close()
            except Exception: pass
            self.browser = None
        if self.playwright:
            try: await self.playwright.stop()
            except Exception: pass
            self.playwright = None

    async def track_parcel(self, tracking_code: str) -> Dict:
        """
        Retrieves status using the GLS REST API.
        """
        if not self.context:
            await self.start()

        base_url = self.config.get("gls_url", "https://gls-group.com/app/service/open/rest/IT/it/rstt030")
        url = f"{base_url}?match={tracking_code.strip()}&type=NAT"
        
        results = {
            "success": False,
            "data": [], 
            "message": "",
            "retrieval_date": None
        }

        try:
            logger.info(f"Retrieving GLS tracking data from {url}...")
            response = await self.context.request.get(url)
            
            # If 404, try International fallback URL
            if response.status == 404:
                fallback_base = self.config.get("gls_fallback_url", "https://gls-group.com/app/service/open/rest/GROUP/en/rstt028")
                fallback_url = f"{fallback_base}/{tracking_code.strip()}?caller=witt002"
                logger.info(f"Parcel not found on national GLS endpoint. Trying fallback: {fallback_url}...")
                response = await self.context.request.get(fallback_url)

            if response.status == 200:
                body = await response.json()
                results["success"] = True
                results["data"] = self._parse_gls_data(body)
                results["retrieval_date"] = datetime.date.today().strftime("%Y-%m-%d")
            else:
                resp_text = await response.text()
                cat, msg = classify_error(status_code=response.status, response_text=resp_text, use_tor=self.use_tor)
                results["error_type"] = cat
                results["message"] = msg

        except Exception as e:
            logger.error(f"Error during GLS tracking: {e}")
            cat, msg = classify_error(exception=e, use_tor=self.use_tor)
            results["error_type"] = cat
            results["message"] = msg
        finally:
            await self.stop()

        return results

    def _parse_gls_data(self, data: Any) -> List[str]:
        parsed = []
        
        # Handle list or dict top level
        if isinstance(data, list):
            shipments = data
        elif isinstance(data, dict):
            shipments = data.get("tuStatus") or data.get("parcels") or data.get("shipments") or ([data] if "history" in data else [data])
        else:
            shipments = []

        for shipment in shipments:
            if not isinstance(shipment, dict):
                continue

            # Address / Route summary if available
            addresses = shipment.get("addresses") or []
            shipper_info = ""
            delivery_info = ""
            for addr in addresses:
                if isinstance(addr, dict):
                    addr_type = addr.get("type")
                    val_name = addr.get("value", {}).get("name1", "") if isinstance(addr.get("value"), dict) else ""
                    if addr_type == "SHIPPER" and val_name:
                        shipper_info = val_name
                    elif addr_type == "DELIVERY" and val_name:
                        delivery_info = val_name

            if shipper_info or delivery_info:
                parsed.append(f"Route: {shipper_info} -> {delivery_info}")

            # History event entries
            history = shipment.get("history") or []
            for event in history:
                if not isinstance(event, dict):
                    continue
                date_part = event.get("date", "")
                time_part = event.get("time", "")
                if date_part and time_part:
                    date_str = f"{date_part} {time_part}"
                else:
                    date_str = date_part or time_part or event.get("evtDateTime") or event.get("dateTime") or "Unknown Date"

                status = event.get("evtDscr") or event.get("status") or event.get("description") or "Unknown Status"
                
                # City / Location extraction
                addr = event.get("address")
                city = ""
                if isinstance(addr, dict):
                    city = addr.get("city") or ""
                elif isinstance(addr, str):
                    city = addr
                if not city:
                    city = event.get("city") or event.get("location") or ""

                entry = f"{date_str} | {status}"
                if city:
                    entry += f" | {city}"
                
                note = event.get("note")
                if note:
                    entry += f" (Note: {note})"

                parsed.append(entry)

            # Fallback if no history
            if not history:
                progress = shipment.get("progressBar", {})
                curr_status = (isinstance(progress, dict) and progress.get("statusText")) or shipment.get("tuStatus") or shipment.get("status") or "Unknown Status"
                ref_no = shipment.get("referenceNo") or shipment.get("tuNo") or ""
                entry = f"Status: {curr_status}"
                if ref_no:
                    entry += f" (Ref: {ref_no})"
                parsed.append(entry)

        return parsed


if __name__ == "__main__":
    # verification run
    tracker = PosteTracker()

    # Mock run won't work without internet, but code is valid.

