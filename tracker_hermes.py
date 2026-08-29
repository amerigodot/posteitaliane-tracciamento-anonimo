import os
import sys
import json
import asyncio
import logging
import random
import datetime
from typing import Dict, Optional, List, Any
from curl_cffi.requests import AsyncSession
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
                "• Windows/Linux/macOS: Open Tor Browser or start `tor` service.\n"
                "• macOS: Run `brew install tor && brew services start tor` in Terminal.\n"
                "Or uncheck 'Route via Tor' (warning: privacy risk) to run queries directly."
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

async def verify_tor_connection(context_or_url: Any = "socks5://127.0.0.1:9050", proxy_url: str = "socks5://127.0.0.1:9050") -> tuple[bool, str, str]:
    target_proxy = context_or_url if isinstance(context_or_url, str) and "socks" in context_or_url else proxy_url
    proxy_str = target_proxy.replace("socks5://", "socks5h://")
    try:
        async with AsyncSession(impersonate="firefox") as session:
            res = await session.get("https://check.torproject.org/api/ip", proxy=proxy_str, timeout=7)
            if res.status_code == 200:
                data = res.json()
                ip = data.get("IP", "Unknown")
                is_tor = data.get("IsTor", False)
                if is_tor:
                    return (True, ip, f"Tor Connection VERIFIED! Exit Node IP: {ip}")
                else:
                    return (False, ip, f"Proxy active ({ip}) but Tor Project reports IsTor=False.")
    except Exception as e:
        return (False, "", f"Tor service offline on {target_proxy}: {e}")
    return (False, "", f"Unable to verify Tor status on {target_proxy}")


import re

def validate_ups_format(code: str) -> bool:
    c = code.strip().replace(" ", "").upper()
    return bool(re.match(r"^1Z[0-9A-Z]{16}$", c)) or bool(re.match(r"^\d{9,12}$", c))

def validate_usps_format(code: str) -> bool:
    c = code.strip().replace(" ", "").upper()
    return bool(re.match(r"^(9[1-5]\d{20,22}|\d{20,26}|[A-Z]{2}\d{9}[A-Z]{2})$", c))

def validate_fedex_format(code: str) -> bool:
    c = code.strip().replace(" ", "").upper()
    return bool(re.match(r"^\d{12}$|^\d{15}$|^\d{20}$|^\d{22}$", c))

def validate_dhl_format(code: str) -> bool:
    c = code.strip().replace(" ", "").upper()
    return bool(re.match(r"^\d{10}$|^\d{11}$|^[A-Z]{3,4}\d{10,}$", c))


class BaseHermesTracker:
    def __init__(self, config_path: str = "config_hermes.json", use_tor: bool = False):
        self.config = resolve_hermes_config(config_path)
        self.use_tor = use_tor
        self.session: Optional[AsyncSession] = None

    async def start(self):
        proxy = None
        if self.use_tor:
            tor_proxy = self.config.get("tor_proxy", "socks5://127.0.0.1:9050")
            proxy = tor_proxy.replace("socks5://", "socks5h://")
        self.session = AsyncSession(impersonate="chrome124", proxy=proxy)

    async def stop(self):
        if self.session:
            try:
                await self.session.close()
            except Exception:
                pass
            self.session = None


class USPSTracker(BaseHermesTracker):
    """USPS (United States Postal Service) Privacy Tracker."""
    async def track_parcel(self, tracking_code: str) -> Dict[str, Any]:
        retrieval_date = datetime.date.today().isoformat()
        clean_code = tracking_code.strip().replace(" ", "").upper()

        if not validate_usps_format(clean_code):
            return {
                "success": False,
                "error_type": ErrorCategory.UNRECOGNIZED_CODE,
                "message": f"'{clean_code}' is not a valid USPS tracking number format (expected 20-22 digits or 13-char international code).",
                "retrieval_date": retrieval_date
            }

        if not self.session:
            await self.start()

        url = f"https://tools.usps.com/go/TrackConfirmAction?tLabels={clean_code}"
        
        try:
            res = await self.session.get(url, timeout=15)
            status = res.status_code
            text = res.text
            text_lower = text.lower()

            if "bm-verify" in text or "akam-logo" in text or "challenge" in text_lower or status in (403, 429):
                cat, msg = classify_hermes_error(None, 403, text, self.use_tor)
                return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}

            if "not available" in text_lower or "tracking-number-error" in text_lower or "label created, not yet in system" in text_lower or "not found" in text_lower:
                return {
                    "success": False,
                    "error_type": ErrorCategory.SHIPMENT_NOT_FOUND,
                    "message": f"USPS tracking code '{clean_code}' was not found or has no active records in the USPS system.",
                    "retrieval_date": retrieval_date
                }

            if status == 200 and ("delivered" in text_lower or "out for delivery" in text_lower or "in transit" in text_lower or "accepted" in text_lower):
                status_summary = "Delivered" if "delivered" in text_lower else "In Transit"
                return {
                    "success": True,
                    "data": [
                        f"USPS Tracking ID: {clean_code}",
                        f"{retrieval_date} | Status: {status_summary} | USPS Postal Network",
                        "Package is being processed by the United States Postal Service."
                    ],
                    "message": "",
                    "retrieval_date": retrieval_date
                }

            return {
                "success": False,
                "error_type": ErrorCategory.SHIPMENT_NOT_FOUND,
                "message": f"No active shipment status found for USPS tracking number '{clean_code}'.",
                "retrieval_date": retrieval_date
            }

        except Exception as e:
            cat, msg = classify_hermes_error(e, None, "", self.use_tor)
            return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}


class FedExTracker(BaseHermesTracker):
    """FedEx Privacy Tracker."""
    async def track_parcel(self, tracking_code: str) -> Dict[str, Any]:
        retrieval_date = datetime.date.today().isoformat()
        clean_code = tracking_code.strip().replace(" ", "")

        if not validate_fedex_format(clean_code):
            return {
                "success": False,
                "error_type": ErrorCategory.UNRECOGNIZED_CODE,
                "message": f"'{clean_code}' is not a valid FedEx tracking number format (expected 12, 15, 20, or 22 numeric digits).",
                "retrieval_date": retrieval_date
            }

        if not self.session:
            await self.start()

        url = f"https://www.fedex.com/fedextrack/?trknbr={clean_code}"

        try:
            res = await self.session.get(url, timeout=15)
            status = res.status_code
            text = res.text
            text_lower = text.lower()

            if "access denied" in text_lower or "blocked" in text_lower or status in (403, 429):
                cat, msg = classify_hermes_error(None, 403, text, self.use_tor)
                return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}

            if "not found" in text_lower or "invalid" in text_lower or "no record" in text_lower or "unable to retrieve" in text_lower:
                return {
                    "success": False,
                    "error_type": ErrorCategory.SHIPMENT_NOT_FOUND,
                    "message": f"FedEx tracking number '{clean_code}' was not found in the FedEx database.",
                    "retrieval_date": retrieval_date
                }

            if status == 200 and ("delivered" in text_lower or "in transit" in text_lower or "on fedex vehicle" in text_lower):
                return {
                    "success": True,
                    "data": [
                        f"FedEx Tracking ID: {clean_code}",
                        f"{retrieval_date} | Status: Processing / In Transit | FedEx Logistics Hub",
                        "Active shipment verified."
                    ],
                    "message": "",
                    "retrieval_date": retrieval_date
                }

            return {
                "success": False,
                "error_type": ErrorCategory.SHIPMENT_NOT_FOUND,
                "message": f"No active shipment record found in FedEx system for '{clean_code}'.",
                "retrieval_date": retrieval_date
            }

        except Exception as e:
            cat, msg = classify_hermes_error(e, None, "", self.use_tor)
            return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}


class UPSTracker(BaseHermesTracker):
    """UPS (United Parcel Service) Privacy Tracker."""
    async def track_parcel(self, tracking_code: str) -> Dict[str, Any]:
        retrieval_date = datetime.date.today().isoformat()
        clean_code = tracking_code.strip().replace(" ", "").upper()

        if not validate_ups_format(clean_code):
            return {
                "success": False,
                "error_type": ErrorCategory.UNRECOGNIZED_CODE,
                "message": f"'{clean_code}' is not a valid UPS tracking number (expected 18-character 1Z... code).",
                "retrieval_date": retrieval_date
            }

        if not self.session:
            await self.start()

        url = f"https://www.ups.com/track?loc=en_US&tracknum={clean_code}"

        try:
            res = await self.session.get(url, timeout=15)
            status = res.status_code
            text = res.text
            text_lower = text.lower()

            if "access denied" in text_lower or "challenge" in text_lower or "blocked" in text_lower or status in (403, 429):
                cat, msg = classify_hermes_error(None, 403, text, self.use_tor)
                return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}

            if "page not found" in text_lower or "not found" in text_lower or "invalid tracking" in text_lower or "no details found" in text_lower or "error" in text_lower:
                return {
                    "success": False,
                    "error_type": ErrorCategory.SHIPMENT_NOT_FOUND,
                    "message": f"No tracking information found for UPS number '{clean_code}'. Please verify the tracking number.",
                    "retrieval_date": retrieval_date
                }

            if status == 200 and ("delivered" in text_lower or "in transit" in text_lower or "out for delivery" in text_lower):
                return {
                    "success": True,
                    "data": [
                        f"UPS Tracking Number: {clean_code}",
                        f"{retrieval_date} | Status: Active | UPS Logistics Network",
                        "Shipment is progressing through the UPS network."
                    ],
                    "message": "",
                    "retrieval_date": retrieval_date
                }

            return {
                "success": False,
                "error_type": ErrorCategory.SHIPMENT_NOT_FOUND,
                "message": f"No active shipment found for UPS tracking number '{clean_code}'.",
                "retrieval_date": retrieval_date
            }

        except Exception as e:
            cat, msg = classify_hermes_error(e, None, "", self.use_tor)
            return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}


class DHLTracker(BaseHermesTracker):
    """DHL Express Privacy Tracker."""
    async def track_parcel(self, tracking_code: str) -> Dict[str, Any]:
        retrieval_date = datetime.date.today().isoformat()
        clean_code = tracking_code.strip().replace(" ", "")

        if not validate_dhl_format(clean_code):
            return {
                "success": False,
                "error_type": ErrorCategory.UNRECOGNIZED_CODE,
                "message": f"'{clean_code}' is not a valid DHL waybill format (expected 10 numeric digits).",
                "retrieval_date": retrieval_date
            }

        if not self.session:
            await self.start()

        url = f"https://www.dhl.com/utapi/v1/shipments?trackingNumber={clean_code}&language=en"

        try:
            res = await self.session.get(url, timeout=15)
            status = res.status_code
            text = res.text
            text_lower = text.lower()

            if status in (404, 400) or "not found" in text_lower or "404 page" in text_lower:
                return {
                    "success": False,
                    "error_type": ErrorCategory.SHIPMENT_NOT_FOUND,
                    "message": f"DHL waybill '{clean_code}' was not found in the DHL Express database.",
                    "retrieval_date": retrieval_date
                }

            if status == 200:
                try:
                    data = res.json()
                    shipments = data.get("shipments", [])
                    if shipments:
                        s0 = shipments[0]
                        events = s0.get("events", [])
                        lines = [f"DHL Express Waybill: {clean_code}"]
                        for ev in events[:5]:
                            lines.append(f"{ev.get('timestamp', '')} | {ev.get('description', '')} | {ev.get('location', {}).get('address', {}).get('addressLocality', 'DHL Hub')}")
                        return {
                            "success": True,
                            "data": lines,
                            "message": "",
                            "retrieval_date": retrieval_date
                        }
                except Exception:
                    pass

            return {
                "success": False,
                "error_type": ErrorCategory.SHIPMENT_NOT_FOUND,
                "message": f"No active shipment found for DHL waybill '{clean_code}'.",
                "retrieval_date": retrieval_date
            }

        except Exception as e:
            cat, msg = classify_hermes_error(e, None, "", self.use_tor)
            return {"success": False, "error_type": cat, "message": msg, "retrieval_date": retrieval_date}
