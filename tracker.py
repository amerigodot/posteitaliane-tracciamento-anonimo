import os
import sys
import asyncio
import json
import logging
import random
import datetime
from typing import Dict, Optional, List, Any
from curl_cffi.requests import AsyncSession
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
        if any(k in exc_str for k in tor_offline_triggers) or is_port_refused or "proxy" in exc_str or "socks" in exc_str:
            return (
                ErrorCategory.TOR_OFFLINE,
                "Tor SOCKS5 service is offline or not running on port 9050/9150.\n"
                "• Windows/Linux/macOS: Open Tor Browser or start `tor` service.\n"
                "• macOS only: Run `brew install tor && brew services start tor` in Terminal.\n"
                "Or uncheck 'Route via Tor' (warning: privacy at risk) to run queries directly."
            )

        tor_exc_keywords = ["proxy", "socks", "connection", "tunnel", "timeout", "net::err", "reset", "closed", "empty_response", "drop", "refused", "eof"]
        tor_block_keywords = ["cloudflare", "just a moment", "turnstile", "challenge", "access denied", "blocked", "forbidden", "captcha", "security check", "attention required"]
        if status_code in (403, 429, 503) or any(k in text_lower for k in tor_block_keywords) or any(k in exc_str for k in tor_exc_keywords):
            return (
                ErrorCategory.TOR_BLOCKAGE,
                "Request blocked, challenged, or timed out over Tor network.\n"
                "• Carrier security filters may be blocking your current Tor Exit Node IP.\n"
                "• Recommended action: Rotate Tor circuit (new identity) or try again in a few moments."
            )
        if status_code and status_code not in (200, 404):
            return (
                ErrorCategory.TOR_BLOCKAGE,
                f"Carrier server returned HTTP {status_code} over Tor network. Carrier firewall may be filtering Tor exit nodes."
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


DEFAULT_CONFIG = {
    "url": "https://www.poste.it/cerca/index.html",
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
    
    return DEFAULT_CONFIG


class BasePoseidonTracker:
    def __init__(self, config_path: str = "config.json", use_tor: bool = False):
        self.config = resolve_config(config_path)
        self.use_tor = use_tor
        self.session: Optional[AsyncSession] = None

    async def start(self):
        proxy = None
        if self.use_tor:
            tor_proxy = self.config.get("tor_proxy", "socks5://127.0.0.1:9050")
            proxy = tor_proxy.replace("socks5://", "socks5h://")
        self.session = AsyncSession(impersonate="firefox", proxy=proxy)

    async def stop(self):
        if self.session:
            try:
                await self.session.close()
            except Exception:
                pass
            self.session = None


import re

def validate_poste_format(code: str) -> bool:
    c = code.strip().replace(" ", "").upper()
    return bool(re.match(r"^([A-Z]{2}\d{9}[A-Z]{2}|\d{10,15}|[A-Z0-9]{9,16})$", c))

def validate_inpost_format(code: str) -> bool:
    c = code.strip().replace(" ", "")
    return bool(re.match(r"^\d{24}$", c))

def validate_brt_format(code: str) -> bool:
    c = code.strip().replace(" ", "")
    return bool(re.match(r"^\d{12,14}$|^[A-Z0-9]{7,18}$", c))

def validate_gls_format(code: str) -> bool:
    c = code.strip().replace(" ", "").upper()
    return bool(re.match(r"^[A-Z0-9]{8,15}$", c))


class PosteTracker(BasePoseidonTracker):
    """Poste Italiane Privacy Tracker."""
    async def track_parcel(self, tracking_code: str) -> Dict:
        retrieval_date = datetime.date.today().strftime("%Y-%m-%d")
        clean_code = tracking_code.strip().replace(" ", "").upper()

        results = {
            "success": False,
            "data": [],
            "message": "",
            "retrieval_date": None
        }

        if not validate_poste_format(clean_code):
            results["error_type"] = ErrorCategory.UNRECOGNIZED_CODE
            results["message"] = f"'{clean_code}' non è un formato di tracciamento valido per Poste Italiane (atteso codice alfanumerico o internazionale a 13-14 caratteri)."
            return results

        if not self.session:
            await self.start()

        api_url = "https://www.poste.it/online/dovequando/DQ-REST/ricercasemplice"
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": "https://www.poste.it",
            "Referer": "https://www.poste.it/cerca/index.html"
        }
        payload = {
            "tipoRichiedente": "WEB",
            "codiceSpedizione": clean_code,
            "periodoRicerca": 1
        }

        try:
            logger.info(f"Retrieving Poste Italiane tracking data for {clean_code}...")
            # Establish session cookies first
            try:
                await self.session.get("https://www.poste.it/cerca/index.html", timeout=10)
            except Exception:
                pass

            response = await self.session.post(api_url, json=payload, headers=headers, timeout=20)

            if response.status_code == 200:
                try:
                    data = response.json()
                    esito = str(data.get("esitoRicerca", ""))

                    if esito == "2" or not esito:
                        results["error_type"] = ErrorCategory.SHIPMENT_NOT_FOUND
                        results["message"] = f"Nessuna spedizione trovata nei sistemi Poste Italiane per il codice '{clean_code}'. Verifica il codice inserito."
                        return results

                    if esito == "3":
                        results["success"] = True
                        stato_code = str(data.get("stato", ""))
                        stato_map = {
                            "1": "Presa in carico",
                            "2": "In lavorazione",
                            "3": "In transito",
                            "4": "In consegna",
                            "5": "Consegnata"
                        }
                        stato_desc = data.get("descrizioneStatoSintesi") or data.get("sintesiStato") or stato_map.get(stato_code, f"Stato {stato_code}")
                        parsed = [f"Poste Italiane: {clean_code} | Stato: {stato_desc}"]
                        movimenti = data.get("listaMovimenti") or []
                        for m in movimenti:
                            data_raw = m.get("dataOra") or m.get("dataOraMovimento") or m.get("dataMovimento") or m.get("data") or ""
                            if isinstance(data_raw, (int, float)) and data_raw > 10000000000:
                                try:
                                    data_mov = datetime.datetime.fromtimestamp(data_raw / 1000).strftime("%Y-%m-%d %H:%M")
                                except Exception:
                                    data_mov = str(data_raw)
                            else:
                                data_mov = str(data_raw)

                            desc = m.get("statoLavorazione") or m.get("descrizioneMovimento") or m.get("stato") or m.get("faseDescrizione") or ""
                            luogo = m.get("luogo") or m.get("struttura") or ""
                            entry = f"{data_mov} | {desc}"
                            if luogo:
                                entry += f" | {luogo}"
                            parsed.append(entry)

                        if len(parsed) == 1:
                            parsed.append(f"{retrieval_date} | Spedizione registrata nei sistemi Poste Italiane.")

                        results["data"] = parsed
                        results["retrieval_date"] = retrieval_date
                        return results

                except Exception as e:
                    logger.warning(f"Failed to parse Poste JSON response: {e}")

            # Fallback error classification
            cat, msg = classify_error(status_code=response.status_code, response_text=response.text, use_tor=self.use_tor)
            results["error_type"] = cat
            results["message"] = msg

        except Exception as e:
            logger.error(f"Error during Poste tracking: {e}")
            cat, msg = classify_error(exception=e, use_tor=self.use_tor)
            results["error_type"] = cat
            results["message"] = msg
        finally:
            await self.stop()

        return results


class InPostTracker(BasePoseidonTracker):
    """InPost Privacy Tracker."""
    async def track_parcel(self, tracking_code: str) -> Dict:
        clean_code = tracking_code.strip().replace(" ", "")
        results = {"success": False, "data": [], "message": "", "retrieval_date": None}

        if not validate_inpost_format(clean_code):
            results["error_type"] = ErrorCategory.UNRECOGNIZED_CODE
            results["message"] = f"'{clean_code}' non è un formato valido per InPost (atteso codice numerico a 24 cifre)."
            return results

        if not self.session:
            await self.start()

        base_url = self.config.get("inpost_url", "https://api-shipx-it.easypack24.net/v1/tracking")
        url = f"{base_url}/{clean_code}"

        results = {"success": False, "data": [], "message": "", "retrieval_date": None}

        try:
            logger.info(f"Retrieving InPost tracking data from {url}...")
            response = await self.session.get(url, timeout=15)

            if response.status_code == 404:
                fallback_base = self.config.get("inpost_fallback_url", "https://api-shipx-pl.easypack24.net/v1/tracking")
                fallback_url = f"{fallback_base}/{clean_code}"
                logger.info(f"Parcel not found in Italy. Trying Polish fallback: {fallback_url}...")
                response = await self.session.get(fallback_url, timeout=15)

            if response.status_code == 200:
                body = response.json()
                results["success"] = True
                results["data"] = self._parse_inpost_data(body)
                results["retrieval_date"] = datetime.date.today().strftime("%Y-%m-%d")
            else:
                cat, msg = classify_error(status_code=response.status_code, response_text=response.text, use_tor=self.use_tor)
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
        events = data.get("events") or data.get("tracking_details") or []
        
        for event in events:
            date_str = event.get("date") or event.get("datetime") or event.get("created_at") or "Unknown Date"
            if "T" in date_str:
                try:
                    dt = datetime.datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                    date_str = dt.strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
            
            status = event.get("status") or event.get("eventDescription") or event.get("name") or "Unknown Status"
            location = event.get("agency") or event.get("location") or event.get("office") or ""
            
            entry = f"{date_str} | {status}"
            if location:
                entry += f" | {location}"
            parsed.append(entry)
            
        if not parsed:
            curr_status = data.get("status", "Unknown Status")
            updated = data.get("updated_at") or data.get("created_at") or ""
            entry = f"Current Status: {curr_status}"
            if updated:
                entry = f"{updated} | {entry}"
            parsed.append(entry)
            
        return parsed


class BRTTracker(BasePoseidonTracker):
    """BRT Privacy Tracker."""
    async def track_parcel(self, tracking_code: str) -> Dict:
        clean_code = tracking_code.strip().replace(" ", "")
        results = {"success": False, "data": [], "message": "", "retrieval_date": None}

        if not validate_brt_format(clean_code):
            results["error_type"] = ErrorCategory.UNRECOGNIZED_CODE
            results["message"] = f"'{clean_code}' non è un formato valido per BRT (atteso numero spedizione a 12 cifre o codice riferimento)."
            return results

        if not self.session:
            await self.start()

        # Prefer nspediz (shipment number) first, then fallback to chisono (customer/reference ID)
        urls_to_try = [
            f"https://vas.brt.it/vas/sped_det_show.hsm?nspediz={clean_code}",
            f"https://vas.brt.it/vas/sped_det_show.hsm?chisono={clean_code}"
        ]

        last_res = None
        last_exc = None

        try:
            for url in urls_to_try:
                logger.info(f"Retrieving BRT tracking data from {url}...")
                try:
                    res = await self.session.get(url, timeout=15)
                    last_res = res
                    if res and res.status_code == 200:
                        parsed_data = self._parse_brt_html(res.text)
                        if parsed_data:
                            results["success"] = True
                            results["data"] = parsed_data
                            results["retrieval_date"] = datetime.date.today().strftime("%Y-%m-%d")
                            return results
                except Exception as e:
                    logger.warning(f"BRT request to {url} failed: {e}")
                    last_exc = e

            # If no endpoint yielded valid parsed data, classify error using actual response & exception
            status_code = last_res.status_code if last_res else None
            response_text = last_res.text if last_res else ""
            
            if self.use_tor and (last_exc or not last_res or last_res.status_code != 200):
                cat, msg = classify_error(exception=last_exc, status_code=status_code, response_text=response_text, use_tor=True)
            elif response_text and ("non e' presente" in response_text.lower() or "non trovata" in response_text.lower()):
                cat, msg = classify_error(status_code=404, response_text="non trovata", use_tor=False)
            else:
                cat, msg = classify_error(exception=last_exc, status_code=status_code, response_text=response_text, use_tor=self.use_tor)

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
        clean_html = html.unescape(html_text).replace("&nbsp;", " ")
        tables = re.findall(r'<table[^>]*>(.*?)</table>', clean_html, re.IGNORECASE | re.DOTALL)
        
        route_sender = ""
        route_dest = ""
        ship_no = ""
        sender_ref = ""
        nature_goods = ""
        colli = ""
        weight = ""
        volume = ""
        
        for t in tables:
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.IGNORECASE | re.DOTALL)
            for r in rows:
                cells = re.findall(r'<td[^>]*>(.*?)</td>', r, re.IGNORECASE | re.DOTALL)
                clean_cells = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', c)).strip() for c in cells if c.strip()]
                
                if len(clean_cells) >= 2:
                    k = clean_cells[0].lower().strip()
                    v = clean_cells[1].strip()
                    if "n. spedizione" in k:
                        ship_no = v
                    elif "riferimento mittente" in k:
                        sender_ref = v
                    elif "mittente" in k:
                        route_sender = v
                    elif "destinatario" in k or "filiale di arrivo" in k:
                        if not route_dest: route_dest = v
                    elif "natura merce" in k:
                        row_text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r)).strip()
                        nm_match = re.search(r'natura merce\s*[:\s]*([^Colli|Peso|Volume]+)', row_text, re.I)
                        if nm_match:
                            nature_goods = nm_match.group(1).strip()
                        c_match = re.search(r'colli\s*[:\s]*([\d\.]+)', row_text, re.I)
                        if c_match:
                            colli = c_match.group(1).strip()
                        w_match = re.search(r'peso[^:\d]*[:\s]*([\d\.,]+)', row_text, re.I)
                        if w_match:
                            weight = w_match.group(1).strip()
                        v_match = re.search(r'volume[^:\d]*[:\s]*([\d\.,]+)', row_text, re.I)
                        if v_match:
                            volume = v_match.group(1).strip()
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

        meta_parts = []
        if route_sender or route_dest:
            meta_parts.append(f"Route: {route_sender or 'N/A'} -> {route_dest or 'N/A'}")
        if ship_no:
            meta_parts.append(f"Shipment No: {ship_no}")
        if nature_goods:
            meta_parts.append(f"Goods: {nature_goods}")
        if colli:
            meta_parts.append(f"Packages: {colli}")
        if weight:
            meta_parts.append(f"Weight: {weight} kg")
        if volume:
            meta_parts.append(f"Volume: {volume} m³")
        if sender_ref:
            meta_parts.append(f"Sender Ref: {sender_ref}")

        if meta_parts:
            parsed.insert(0, " | ".join(meta_parts))

        return parsed


class GLSTracker(BasePoseidonTracker):
    """GLS Privacy Tracker."""
    async def track_parcel(self, tracking_code: str) -> Dict:
        clean_code = tracking_code.strip().replace(" ", "").upper()
        results = {"success": False, "data": [], "message": "", "retrieval_date": None}

        if not validate_gls_format(clean_code):
            results["error_type"] = ErrorCategory.UNRECOGNIZED_CODE
            results["message"] = f"'{clean_code}' non è un formato valido per GLS (atteso codice di 8-15 caratteri alfanumerici)."
            return results

        if not self.session:
            await self.start()

        base_url = self.config.get("gls_url", "https://gls-group.com/app/service/open/rest/IT/it/rstt030")
        url = f"{base_url}?match={clean_code}&type=NAT"

        try:
            logger.info(f"Retrieving GLS tracking data from {url}...")
            response = await self.session.get(url, timeout=15)

            if response.status_code == 404:
                fallback_base = self.config.get("gls_fallback_url", "https://gls-group.com/app/service/open/rest/GROUP/en/rstt028")
                fallback_url = f"{fallback_base}/{clean_code}?caller=witt002"
                logger.info(f"Parcel not found on national GLS endpoint. Trying fallback: {fallback_url}...")
                response = await self.session.get(fallback_url, timeout=15)

            if response.status_code == 200:
                body = response.json()
                results["success"] = True
                results["data"] = self._parse_gls_data(body)
                results["retrieval_date"] = datetime.date.today().strftime("%Y-%m-%d")
            else:
                cat, msg = classify_error(status_code=response.status_code, response_text=response.text, use_tor=self.use_tor)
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
        if isinstance(data, list):
            shipments = data
        elif isinstance(data, dict):
            shipments = data.get("tuStatus") or data.get("parcels") or data.get("shipments") or ([data] if "history" in data else [data])
        else:
            shipments = []

        for shipment in shipments:
            if not isinstance(shipment, dict):
                continue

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

            if not history:
                progress = shipment.get("progressBar", {})
                curr_status = (isinstance(progress, dict) and progress.get("statusText")) or shipment.get("tuStatus") or shipment.get("status") or "Unknown Status"
                ref_no = shipment.get("referenceNo") or shipment.get("tuNo") or ""
                entry = f"Status: {curr_status}"
                if ref_no:
                    entry += f" (Ref: {ref_no})"
                parsed.append(entry)

        return parsed
