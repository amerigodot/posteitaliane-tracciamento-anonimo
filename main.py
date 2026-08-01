import os
import sys
import asyncio
import argparse

# Configure PyInstaller bundle environment paths
if getattr(sys, 'frozen', False):
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    meipass = getattr(sys, '_MEIPASS', exe_dir)
    bundled_browsers = os.path.join(exe_dir, "playwright-browsers")
    if not os.path.exists(bundled_browsers):
        bundled_browsers = os.path.join(meipass, "playwright-browsers")
    if os.path.exists(bundled_browsers):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = bundled_browsers

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import print as rprint
from tracker import PosteTracker, InPostTracker, BRTTracker, GLSTracker

console = Console()

def print_header():
    header = r"""[bold cyan]
  __________________    ____________________.___________   ________    _______   
  \______   \_____  \  /   _____/\_   _____/|   \______ \  \_____  \   \      \  
   |     ___//   |   \ \_____  \  |    __)_ |   ||    |  \  /   |   \  /   |   \ 
   |    |   /    |    \/        \ |        \|   ||    `   \/    |    \/    |    \
   |____|   \_______  /_______  //_______  /|___/_______  /\_______  /\____|__  /
                    \/        \/         \/             \/         \/         \/ [/bold cyan]
  [italic white]Privacy-Preserving Untraceable Parcel Tracker[/italic white]"""
    console.print(Panel(header, border_style="cyan"))

def detect_carrier(code: str) -> str:
    clean_code = code.strip().replace(" ", "")
    # InPost Italy uses a 24-digit numeric code
    if len(clean_code) == 24 and clean_code.isdigit():
        return "inpost"
    # BRT (Bartolini) uses 12, 13, 14, or 15-digit numeric codes
    elif 12 <= len(clean_code) <= 15 and clean_code.isdigit():
        return "brt"
    # GLS Italy uses alphanumeric starting with letters (e.g. Y..., Z...) or 9-11 characters (not ending in IT)
    elif clean_code[0].isalpha() and not clean_code.upper().endswith("IT"):
        return "gls"
    return "poste"

async def run_tracker(code, use_tor, carrier_option, config_path):
    if carrier_option == "auto":
        carrier = detect_carrier(code)
    else:
        carrier = carrier_option

    with console.status(f"[bold green]Initializing secure connection for {carrier.upper()}...[/bold green]", spinner="dots"):
        if carrier == "inpost":
            tracker = InPostTracker(config_path=config_path, use_tor=use_tor)
        elif carrier == "brt":
            tracker = BRTTracker(config_path=config_path, use_tor=use_tor)
        elif carrier == "gls":
            tracker = GLSTracker(config_path=config_path, use_tor=use_tor)
        else:
            tracker = PosteTracker(config_path=config_path, use_tor=use_tor)
    
    console.print(f"[bold cyan]Tracking Parcel ({carrier.upper()}):[/bold cyan] {code}")
    if use_tor:
        console.print("[bold yellow]Routing through Tor network...[/bold yellow]")
    
    with console.status("[bold green]Mimicking browser session & retrieving data...[/bold green]", spinner="material"):
        result = await tracker.track_parcel(code)

    if result["success"]:
        console.print(f"[bold green]✓ Tracking Successful[/bold green] [dim]({result['retrieval_date']})[/dim]")
        
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Details", style="dim")
        
        for item in result["data"]:
            # Simple formatting, assuming generic text list
            # In a real app we might parse dates/statuses
            for line in item.split('\n'):
                table.add_row(line)
        
        console.print(table)
    else:
        console.print("[bold red]✗ Tracking Failed[/bold red]")
        err_type = result.get("error_type", "UNKNOWN_ERROR")
        console.print(f"[bold yellow]Category:[/bold yellow] [bold magenta]{err_type}[/bold magenta]")
        console.print(f"[red]Details: {result['message']}[/red]")
        if carrier == "poste":
            console.print("[dim]Check 'debug_screenshot.png' if available.[/dim]")

def main():
    parser = argparse.ArgumentParser(description="Privacy-Preserving Parcel Tracker")
    parser.add_argument("code", nargs="?", default="", help="Tracking code (e.g., ZA123456789IT, InPost 24-digit, BRT 14-digit, or GLS code)")
    parser.add_argument("--web", action="store_true", help="Launch interactive Web GUI Dashboard (http://127.0.0.1:8080)")
    parser.add_argument("--port", type=int, default=8080, help="Port for Web GUI Dashboard (default: 8080)")
    parser.add_argument("--tor", action="store_true", help="Route traffic through Tor (SOCKS5)")
    parser.add_argument("--config", default="config.json", help="Path to configuration file")
    parser.add_argument("--carrier", choices=["auto", "poste", "inpost", "brt", "gls"], default="auto", help="Carrier service (default: auto)")
    
    args = parser.parse_args()
    
    print_header()
    
    if args.web:
        from server import run_server
        run_server(port=args.port)
        sys.exit(0)

    if not args.code:
        console.print("[bold red]Error:[/bold red] Please provide a tracking code or use --web to launch the GUI dashboard.")
        console.print("[dim]Example: poseidon AN660399285  OR  poseidon --web[/dim]")
        sys.exit(1)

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
