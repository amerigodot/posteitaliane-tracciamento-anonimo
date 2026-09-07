#!/usr/bin/env python3
"""
HERMES US Edition Web Server & Dashboard (`server_hermes.py`).
Provides an interactive dark-mode Web UI with Hermes speed ASCII header, US carrier auto-detection
(USPS, FedEx, UPS, DHL), Tor pre-flight exit node IP verification, and actionable offline diagnostics.

Usage:
  python3 server_hermes.py [--port 8090] [--host 127.0.0.1]
"""

import os
import sys
import json
import asyncio
import argparse
import urllib.parse
import threading
import webbrowser
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from tracker_hermes import USPSTracker, FedExTracker, UPSTracker, DHLTracker, verify_tor_connection

def load_embedded_html():
    index_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "index_hermes.html")
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            return f.read()
    return ""

DEFAULT_EMBEDDED_HTML = load_embedded_html()

def detect_us_carrier(code: str) -> str:
    clean = code.strip().replace(" ", "").upper()
    if clean.startswith("1Z") and len(clean) == 18:
        return "ups"
    elif len(clean) == 10 and clean.isdigit():
        return "dhl"
    elif (len(clean) in (12, 15, 20)) and clean.isdigit():
        return "fedex"
    elif clean.endswith("US") or (len(clean) >= 20 and clean.isdigit()):
        return "usps"
    return "usps"

import time
import threading

LAST_HEARTBEAT_TIME = 0.0
TRIGGER_SHUTDOWN = False
SHUTDOWN_REQUEST_TIME = 0.0

def stop_server_process():
    print("\n[Shutdown] Terminating server process cleanly...")
    os._exit(0)

class HermesRequestHandler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        global LAST_HEARTBEAT_TIME
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        if path == "/" or path == "/index.html" or path == "/index_hermes.html":
            LAST_HEARTBEAT_TIME = time.time()
            self.serve_index()
        elif path == "/api/track":
            LAST_HEARTBEAT_TIME = time.time()
            self.handle_track_api(query)
        elif path == "/api/health":
            self.send_json({"status": "ok", "app": "HERMES US Courier Privacy Tracker"})
        else:
            self.send_error(404, "File Not Found")

    def do_POST(self):
        global LAST_HEARTBEAT_TIME, TRIGGER_SHUTDOWN, SHUTDOWN_REQUEST_TIME
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path

        if path == "/api/heartbeat":
            LAST_HEARTBEAT_TIME = time.time()
            TRIGGER_SHUTDOWN = False  # Reset any pending shutdown on heartbeat
            self.send_json({"status": "alive"})
        elif path == "/api/shutdown":
            TRIGGER_SHUTDOWN = True
            SHUTDOWN_REQUEST_TIME = time.time()
            self.send_json({"status": "shutting_down", "message": "Server process is terminating cleanly."})
            def _instant_exit():
                time.sleep(0.3)
                stop_server_process()
            threading.Thread(target=_instant_exit, daemon=True).start()
        else:
            self.send_error(404, "Not Found")

    def serve_index(self):
        meipass = getattr(sys, '_MEIPASS', '')
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        file_dir = os.path.dirname(os.path.abspath(__file__))
        
        candidate_paths = [
            os.path.join(meipass, "web", "index_hermes.html"),
            os.path.join(meipass, "web", "index.html"),
            os.path.join(meipass, "_internal", "web", "index_hermes.html"),
            os.path.join(exe_dir, "web", "index_hermes.html"),
            os.path.join(exe_dir, "_internal", "web", "index_hermes.html"),
            os.path.join(file_dir, "web", "index_hermes.html"),
            os.path.join(os.getcwd(), "web", "index_hermes.html")
        ]

        content = None
        for path in candidate_paths:
            if path and os.path.exists(path):
                try:
                    with open(path, "rb") as f:
                        content = f.read()
                    break
                except Exception:
                    pass

        if not content and DEFAULT_EMBEDDED_HTML:
            content = DEFAULT_EMBEDDED_HTML.encode("utf-8")

        if content:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        else:
            self.send_error(500, "Hermes Dashboard HTML not found")

    def handle_track_api(self, query):
        code = query.get("code", [""])[0].strip()
        carrier_opt = query.get("carrier", ["auto"])[0].strip().lower()
        use_tor = query.get("tor", ["false"])[0].lower() in ["true", "1", "yes"]

        if not code:
            self.send_json({"success": False, "error_type": "INVALID_INPUT", "message": "Tracking code parameter is missing."}, status=400)
            return

        carrier = detect_us_carrier(code) if carrier_opt == "auto" else carrier_opt

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(self._run_async_tracking(code, carrier, use_tor))
            self.send_json(result)
        except Exception as e:
            self.send_json({"success": False, "error_type": "SERVER_ERROR", "message": str(e)}, status=500)
        finally:
            loop.close()

    async def _run_async_tracking(self, code: str, carrier: str, use_tor: bool):
        if carrier == "fedex":
            tracker = FedExTracker(use_tor=use_tor)
        elif carrier == "ups":
            tracker = UPSTracker(use_tor=use_tor)
        elif carrier == "dhl":
            tracker = DHLTracker(use_tor=use_tor)
        else:
            tracker = USPSTracker(use_tor=use_tor)

        try:
            await tracker.start()
            
            tor_verified = False
            exit_ip = ""
            if use_tor:
                tor_verified, exit_ip, _ = await verify_tor_connection(tracker.config.get("tor_proxy", "socks5://127.0.0.1:9050"))

            result = await tracker.track_parcel(code)
            result["carrier"] = carrier
            result["tor_verified"] = tor_verified
            result["exit_ip"] = exit_ip
            return result
        finally:
            await tracker.stop()

    def send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), format % args))

class ReusableHTTPServer(HTTPServer):
    allow_reuse_address = True

def run_hermes_server(host="127.0.0.1", port=8090, open_browser=True):
    httpd = None
    actual_port = port
    for p in range(port, port + 20):
        try:
            httpd = ReusableHTTPServer((host, p), HermesRequestHandler)
            actual_port = p
            break
        except OSError as e:
            if e.errno in (48, 98) or "already in use" in str(e).lower():
                continue
            raise e

    if not httpd:
        print(f"[ERROR] Could not bind to any port in range {port}-{port+19}.")
        sys.exit(1)

    url = f"http://{host}:{actual_port}"
    print(f"\n=======================================================")
    print(f"⚡ HERMES US Courier Privacy Tracker Active at:")
    print(f"   {url}")
    if actual_port != port:
        print(f"   (Notice: Default port {port} in use, bound to {actual_port})")
    print(f"   [Exit Options] Click 'Quit Application' in the browser,")
    print(f"                  close the browser tab, or press Ctrl+C.")
    print(f"=======================================================\n")
    
    if open_browser:
        def _open():
            time.sleep(0.6)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    def shutdown_handler(signum=None, frame=None):
        print("\nShutting down Hermes Web Dashboard cleanly...")
        try:
            httpd.server_close()
        except Exception:
            pass
        os._exit(0)

    def _auto_arrest_monitor():
        time.sleep(8)  # Initial grace period for browser launch
        while True:
            time.sleep(1)
            global LAST_HEARTBEAT_TIME, TRIGGER_SHUTDOWN, SHUTDOWN_REQUEST_TIME
            now = time.time()
            if TRIGGER_SHUTDOWN and (now - SHUTDOWN_REQUEST_TIME > 0.8):
                print("\n[Auto-Arrest] Browser tab closed. Terminating server process cleanly...")
                shutdown_handler()
                break
            elif LAST_HEARTBEAT_TIME > 0 and (now - LAST_HEARTBEAT_TIME > 10):
                print("\n[Auto-Arrest] Inactivity timeout (tab closed for 10s). Terminating server process cleanly...")
                shutdown_handler()
                break

    threading.Thread(target=_auto_arrest_monitor, daemon=True).start()

    import signal
    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)

    try:
        httpd.serve_forever()
    except (KeyboardInterrupt, SystemExit):
        shutdown_handler()

def main():
    parser = argparse.ArgumentParser(description="Hermes Web Dashboard Server")
    parser.add_argument("--host", default="127.0.0.1", help="Host address to bind to (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8090, help="Port to listen on (default: 8090)")
    args = parser.parse_args()

    run_hermes_server(host=args.host, port=args.port)

if __name__ == "__main__":
    main()
