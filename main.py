import asyncio
import argparse
import sys
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import print as rprint
from tracker import PosteTracker, InPostTracker

console = Console()

def print_header():
    header = """
    [bold green]
    ██████╗  ██████╗ ███████╗███████╗██╗   ██╗██████╗ 
    ██╔══██╗██╔═══██╗██╔════╝██╔════╝██║   ██║██╔══██╗
    ██████╔╝██║   ██║███████╗█████╗  ██║   ██║██████╔╝
    ██╔═══╝ ██║   ██║╚════██║██╔══╝  ██║   ██║██╔═══╝ 
    ██║     ╚██████╔╝███████║██║     ╚██████╔╝██║     
    ╚═╝      ╚═════╝ ╚══════╝╚═╝      ╚═════╝ ╚═╝     
    [/bold green]
    [italic white]Privacy-Preserving Parcel Tracker[/italic white]
    """
    console.print(Panel(header, border_style="green"))

def detect_carrier(code: str) -> str:
    clean_code = code.strip().replace(" ", "")
    if len(clean_code) == 24 and clean_code.isdigit():
        return "inpost"
    return "poste"

async def run_tracker(code, use_tor, carrier_option, config_path):
    if carrier_option == "auto":
        carrier = detect_carrier(code)
    else:
        carrier = carrier_option

    with console.status(f"[bold green]Initializing secure connection for {carrier.upper()}...[/bold green]", spinner="dots"):
        if carrier == "inpost":
            tracker = InPostTracker(config_path=config_path, use_tor=use_tor)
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
        console.print(f"[red]Error: {result['message']}[/red]")
        console.print("[dim]Check 'debug_screenshot.png' if available.[/dim]")

def main():
    parser = argparse.ArgumentParser(description="Privacy-Preserving Parcel Tracker")
    parser.add_argument("code", help="Tracking code (e.g., ZA123456789IT or 24-digit InPost code)")
    parser.add_argument("--tor", action="store_true", help="Route traffic through Tor (SOCKS5)")
    parser.add_argument("--config", default="config.json", help="Path to configuration file")
    parser.add_argument("--carrier", choices=["auto", "poste", "inpost"], default="auto", help="Carrier service (default: auto)")
    
    args = parser.parse_args()
    
    print_header()
    
    try:
        asyncio.run(run_tracker(args.code, args.tor, args.carrier, args.config))
    except KeyboardInterrupt:
        console.print("\n[bold red]Aborted by user.[/bold red]")
    except Exception as e:
        console.print(f"\n[bold red]Unexpected Error: {e}[/bold red]")

if __name__ == "__main__":
    main()
