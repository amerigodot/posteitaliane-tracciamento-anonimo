import asyncio
import argparse
import sys
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import print as rprint
from tracker import PosteTracker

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

async def run_tracker(code, use_tor):
    with console.status("[bold green]Initializing secure connection...[/bold green]", spinner="dots"):
        tracker = PosteTracker(use_tor=use_tor)
    
    console.print(f"[bold cyan]Tracking Parcel:[/bold cyan] {code}")
    if use_tor:
        console.print("[bold yellow]Routing through Tor network...[/bold yellow]")
    
    with console.status("[bold green]Mimicking browser session & retrieving data...[/bold green]", spinner="material"):
        result = await tracker.track_parcel(code)

    if result["success"]:
        console.print(f"[bold green]✓ Tracking Successful[/bold green] [dim]({result['execution_time']:.2f}s)[/dim]")
        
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
    parser = argparse.ArgumentParser(description="Poste Italiane Tracker (Privacy Focused)")
    parser.add_argument("code", help="Tracking code (e.g., 123456789012)")
    parser.add_argument("--tor", action="store_true", help="Route traffic through Tor (SOCKS5)")
    parser.add_argument("--config", default="config.json", help="Path to configuration file")
    
    args = parser.parse_args()
    
    print_header()
    
    try:
        asyncio.run(run_tracker(args.code, args.tor))
    except KeyboardInterrupt:
        console.print("\n[bold red]Aborted by user.[/bold red]")
    except Exception as e:
        console.print(f"\n[bold red]Unexpected Error: {e}[/bold red]")

if __name__ == "__main__":
    main()
