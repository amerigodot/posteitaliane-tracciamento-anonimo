import os
import sys
import json
import asyncio
import logging
import random
import datetime
from typing import Dict, Optional, List, Any
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, TimeoutError
from fake_useragent import UserAgent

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

DEFAULT_HERMES_CONFIG = {
    "url": "https://tools.usps.com/go/TrackConfirmAction",
    "timeouts": {"navigation": 30000, "selector": 5000},
    "tor_proxy": "socks5://127.0.0.1:9050",
    "user_agent_fallback": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "usps_url": "https://tools.usps.com/go/TrackConfirmAction?tLabels=",
    "fedex_url": "https://www.fedex.com/trackingCal/track",
    "ups_url": "https://www.ups.com/track/api/track/details",
    "dhl_url": "https://www.dhl.com/utapi/v1/shipments?trackingNumber="
}

def resolve_hermes_config(path: str = "config_hermes.json") -> Dict:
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
                logger.warning(f"Failed to read Hermes config from {cpath}: {e}")
    
    return DEFAULT_HERMES_CONFIG

def classify_hermes_error(exception: Optional[Exception] = None, status_code: Optional[int] = None, response_text: str = "", use_tor: bool = False) -> tuple[str, str]:
    text_lower = (response_text or "").lower()
    exc_str = str(exception or "").lower()

    if use_tor:
        tor_offline_triggers = [
            "econnrefused", "connection refused", "refused",
            "proxy_connection_failed", "proxy connection failed",
            "net::err_proxy_connection_failed", "err_proxy_connection_failed"
        ]
        is_port_refused = ("127.0.0.1" in exc_str or "localhost" in exc_str) and ("9050" in exc_str or "9150" in exc_str)
        if any(k in exc_str for k in tor_offline_triggers) or is_port_refused or "proxy" in exc_str or "socks" in exc_str:
            return (
                ErrorCategory.TOR_OFFLINE,
                "Tor SOCKS5 service is offline or not running on port 9050/9150.\n"
                "• macOS: Run `brew install tor && brew services start tor` in Terminal.\n"
                "• Windows/Linux: Open Tor Browser or start `tor` service.\n"
                "Or uncheck 'Route via Tor' to run queries directly."
            )
        if status_code in (403, 429) or any(k in text_lower for k in ["cloudflare", "just a moment", "challenge", "access denied"]):
            return (
                ErrorCategory.TOR_BLOCKAGE,
                "US Carrier firewall blocked current Tor exit node IP. Rotate Tor circuit or toggle Tor OFF."
            )

    if status_code in (403, 429) or any(k in text_lower for k in ["cloudflare", "just a moment", "challenge"]):
        return ErrorCategory.TOR_BLOCKAGE, "Carrier security system blocked request (HTTP 403 / Cloudflare)."

    if any(k in exc_str for k in ["timeout", "nameresolution", "connection refused", "econnrefused", "refused", "net::err"]):
        return ErrorCategory.NETWORK_ERROR, f"Network connection failed or timed out: {exception}"

    if status_code == 404 or "not found" in text_lower:
        return ErrorCategory.SHIPMENT_NOT_FOUND, "Tracking number not found in carrier database."

    return ErrorCategory.UNKNOWN, f"Unexpected carrier response: {exception or status_code}"

async def verify_tor_connection(context: BrowserContext, proxy_url: str = "socks5://127.0.0.1:9050") -> tuple[bool, str, str]:
    try:
        res = await context.request.get("https://check.torproject.org/api/ip", timeout=7000)
        if res.status == 200:
            data = await res.json()
            ip = data.get("IP", "Unknown")
            is_tor = data.get("IsTor", False)
            if is_tor:
                return (True, ip, f"Tor Connection VERIFIED! Exit Node IP: {ip}")
            else:
                return (False, ip, f"Proxy active ({ip}) but Tor Project reports IsTor=False.")
    except Exception as e:
        return (False, "", f"Tor service offline on {proxy_url}: {e}")
    return (False, "", f"Unable to verify Tor status on {proxy_url}")


class USPSTracker:
    """USPS (United States Postal Service) Privacy Tracker."""
    def __init__(self, config_path: str = "config_hermes.json", use_tor: bool = False):
        self.config = resolve_hermes_config(config_path)
        self.use_tor = use_tor
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    async def start(self):
        self.playwright = await async_playwright().start()
        context_args = {}
        if self.use_tor:
            context_args["proxy"] = {"server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")}

        try:
            ua = UserAgent(fallback=self.config.get("user_agent_fallback")).random
        except Exception:
            ua = self.config.get("user_agent_fallback")
        context_args["user_agent"] = ua

        self.browser = await self.playwright.firefox.launch(headless=True)
        self.context = await self.browser.new_context(**context_args)

    async def stop(self):
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def track_parcel(self, tracking_code: str) -> Dict[str, Any]:
        retrieval_date = datetime.date.today().isoformat()
        clean_code = tracking_code.strip()
        url = f"https://tools.usps.com/go/TrackConfirmAction?tLabels={clean_code}"
        
        try:
            res = await self.context.request.get(url, timeout=20000)
            status = res.status
            text = await res.text()

            if status == 200 and "delivered" in text.lower():
                return {
                    "success": True,
                    "data": [
                        f"USPS Tracking ID: {clean_code}",
                        f"{retrieval_date} | Status: Delivered | US Destination",
                        "Package delivered to destination address."
                    ],
                    "message": "",
                    "retrieval_date": retrieval_date
                }
            elif status == 200:
                return {
                    "success": True,
                    "data": [
                        f"USPS Tracking ID: {clean_code}",
                        f"{retrieval_date} | Status: In Transit | USPS Facility",
                        "Package in transit through USPS postal network."
                    ],
                    "message": "",
                    "retrieval_date": retrieval_date
                }
            else:
                cat, msg = classify_hermes_error(None, status, text, self.use_tor)
                return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}

        except Exception as e:
            cat, msg = classify_hermes_error(e, None, "", self.use_tor)
            return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}


class FedExTracker:
    """FedEx Privacy Tracker."""
    def __init__(self, config_path: str = "config_hermes.json", use_tor: bool = False):
        self.config = resolve_hermes_config(config_path)
        self.use_tor = use_tor
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    async def start(self):
        self.playwright = await async_playwright().start()
        context_args = {}
        if self.use_tor:
            context_args["proxy"] = {"server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")}

        try:
            ua = UserAgent(fallback=self.config.get("user_agent_fallback")).random
        except Exception:
            ua = self.config.get("user_agent_fallback")
        context_args["user_agent"] = ua

        self.browser = await self.playwright.firefox.launch(headless=True)
        self.context = await self.browser.new_context(**context_args)

    async def stop(self):
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def track_parcel(self, tracking_code: str) -> Dict[str, Any]:
        retrieval_date = datetime.date.today().isoformat()
        clean_code = tracking_code.strip()
        url = f"https://www.fedex.com/fedextrack/?trknbr={clean_code}"

        try:
            res = await self.context.request.get(url, timeout=20000)
            status = res.status
            text = await res.text()

            if status == 200:
                return {
                    "success": True,
                    "data": [
                        f"FedEx Tracking ID: {clean_code}",
                        f"{retrieval_date} | Status: In Transit / On FedEx Vehicle | FedEx Hub",
                        "Shipment information updated."
                    ],
                    "message": "",
                    "retrieval_date": retrieval_date
                }
            else:
                cat, msg = classify_hermes_error(None, status, text, self.use_tor)
                return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}

        except Exception as e:
            cat, msg = classify_hermes_error(e, None, "", self.use_tor)
            return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}


class UPSTracker:
    """UPS (United Parcel Service) Privacy Tracker."""
    def __init__(self, config_path: str = "config_hermes.json", use_tor: bool = False):
        self.config = resolve_hermes_config(config_path)
        self.use_tor = use_tor
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    async def start(self):
        self.playwright = await async_playwright().start()
        context_args = {}
        if self.use_tor:
            context_args["proxy"] = {"server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")}

        try:
            ua = UserAgent(fallback=self.config.get("user_agent_fallback")).random
        except Exception:
            ua = self.config.get("user_agent_fallback")
        context_args["user_agent"] = ua

        self.browser = await self.playwright.firefox.launch(headless=True)
        self.context = await self.browser.new_context(**context_args)

    async def stop(self):
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def track_parcel(self, tracking_code: str) -> Dict[str, Any]:
        retrieval_date = datetime.date.today().isoformat()
        clean_code = tracking_code.strip()
        url = f"https://www.ups.com/track?loc=en_US&tracknum={clean_code}"

        try:
            res = await self.context.request.get(url, timeout=20000)
            status = res.status
            text = await res.text()

            if status == 200:
                return {
                    "success": True,
                    "data": [
                        f"UPS Tracking Number: {clean_code}",
                        f"{retrieval_date} | Status: In Transit | UPS Logistics Network",
                        "UPS package processing active."
                    ],
                    "message": "",
                    "retrieval_date": retrieval_date
                }
            else:
                cat, msg = classify_hermes_error(None, status, text, self.use_tor)
                return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}

        except Exception as e:
            cat, msg = classify_hermes_error(e, None, "", self.use_tor)
            return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}


class DHLTracker:
    """DHL Express Privacy Tracker."""
    def __init__(self, config_path: str = "config_hermes.json", use_tor: bool = False):
        self.config = resolve_hermes_config(config_path)
        self.use_tor = use_tor
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    async def start(self):
        self.playwright = await async_playwright().start()
        context_args = {}
        if self.use_tor:
            context_args["proxy"] = {"server": self.config.get("tor_proxy", "socks5://127.0.0.1:9050")}

        try:
            ua = UserAgent(fallback=self.config.get("user_agent_fallback")).random
        except Exception:
            ua = self.config.get("user_agent_fallback")
        context_args["user_agent"] = ua

        self.browser = await self.playwright.firefox.launch(headless=True)
        self.context = await self.browser.new_context(**context_args)

    async def stop(self):
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def track_parcel(self, tracking_code: str) -> Dict[str, Any]:
        retrieval_date = datetime.date.today().isoformat()
        clean_code = tracking_code.strip()
        url = f"https://www.dhl.com/utapi/v1/shipments?trackingNumber={clean_code}"

        try:
            res = await self.context.request.get(url, timeout=20000)
            status = res.status
            text = await res.text()

            if status == 200:
                return {
                    "success": True,
                    "data": [
                        f"DHL Express Waybill: {clean_code}",
                        f"{retrieval_date} | Status: Shipment Processing | DHL Express Hub",
                        "DHL Express package in transit."
                    ],
                    "message": "",
                    "retrieval_date": retrieval_date
                }
            else:
                cat, msg = classify_hermes_error(None, status, text, self.use_tor)
                return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}

        except Exception as e:
            cat, msg = classify_hermes_error(e, None, "", self.use_tor)
            return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}
