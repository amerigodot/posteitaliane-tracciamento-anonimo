#!/usr/bin/env python3
"""
HERMES US Courier Privacy Tracker - Main Application (`main_hermes.py`).
Command-Line Interface and automatic Web Dashboard launcher.
"""

import os
import sys
import asyncio
import argparse

# Configure PyInstaller bundle environment paths
if getattr(sys, 'frozen', False):
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    os.chdir(exe_dir)
    meipass = getattr(sys, '_MEIPASS', exe_dir)
    bundled_browsers = os.path.join(exe_dir, "playwright-browsers")
    if not os.path.exists(bundled_browsers):
        bundled_browsers = os.path.join(meipass, "playwright-browsers")
    if os.path.exists(bundled_browsers):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = bundled_browsers

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from tracker_hermes import USPSTracker, FedExTracker, UPSTracker, DHLTracker
from server_hermes import run_hermes_server, detect_us_carrier

console = Console()

def print_header():
    header = r"""[bold cyan]
______  ________________________  ___________________
___  / / /__  ____/__  __ \__   |/  /__  ____/_  ___/
__  /_/ /__  __/  __  /_/ /_  /|_/ /__  __/  _____ \ 
_  __  / _  /___  _  _, _/_  /  / / _  /___  ____/ / 
/_/ /_/  /_____/  /_/ |_| /_/  /_/  /_____/  /____/  [/bold cyan]
  [italic white]Hermes US Courier Privacy Tracker // USPS • FedEx • UPS • DHL[/italic white]"""
    console.print(Panel(header, border_style="cyan"))

async def run_tracker(code: str, use_tor: bool, carrier_option: str, config_path: str):
    carrier = detect_us_carrier(code) if carrier_option == "auto" else carrier_option
    
    console.print(f"[bold cyan]Tracking US Shipment ({carrier.upper()}):[/bold cyan] [yellow]{code}[/yellow]")
    if use_tor:
        console.print("[dim]Routing traffic via Tor SOCKS5 proxy (127.0.0.1:9050)...[/dim]")
    
    if carrier == "fedex":
        tracker = FedExTracker(config_path, use_tor)
    elif carrier == "ups":
        tracker = UPSTracker(config_path, use_tor)
    elif carrier == "dhl":
        tracker = DHLTracker(config_path, use_tor)
    else:
        tracker = USPSTracker(config_path, use_tor)

    try:
        await tracker.start()
        result = await tracker.track_parcel(code)
    finally:
        await tracker.stop()

    if result["success"]:
        console.print(f"\n[bold green]✓ Tracking Successful ({result['retrieval_date']})[/bold green]")
        table = Table(title="Shipment Details", show_header=True, header_style="bold magenta")
        table.add_column("Tracking Status", style="dim")
        for line in result["data"]:
            table.add_row(line)
        console.print(table)
    else:
        console.print(f"\n[bold red]✗ Tracking Failed ({result.get('error_type', 'ERROR')})[/bold red]")
        console.print(f"[red]Details: {result['message']}[/red]")

def main():
    parser = argparse.ArgumentParser(description="HERMES US Courier Privacy Tracker")
    parser.add_argument("code", nargs="?", default="", help="US Tracking code (USPS, FedEx, UPS, or DHL)")
    parser.add_argument("--web", action="store_true", help="Launch interactive Web GUI Dashboard (http://127.0.0.1:8090)")
    parser.add_argument("--port", type=int, default=8090, help="Port for Web GUI Dashboard (default: 8090)")
    parser.add_argument("--tor", action="store_true", help="Route traffic through Tor (SOCKS5)")
    parser.add_argument("--config", default="config_hermes.json", help="Path to configuration file")
    parser.add_argument("--carrier", choices=["auto", "usps", "fedex", "ups", "dhl"], default="auto", help="Carrier service (default: auto)")
    
    args = parser.parse_args()
    print_header()
    
    if args.web or not args.code:
        run_hermes_server(port=args.port, open_browser=True)
        sys.exit(0)

    try:
        asyncio.run(run_tracker(args.code, args.tor, args.carrier, args.config))
    except KeyboardInterrupt:
        console.print("\n[bold red]Aborted by user.[/bold red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Unexpected Error: {e}[/bold red]")
        sys.exit(1)
    
    sys.exit(0)

if __name__ == "__main__":
    main()
