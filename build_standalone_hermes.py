#!/usr/bin/env python3
"""
Automated Cross-Platform PyInstaller Standalone Builder & Packager for HERMES.
Generates 1-Click Launchers (macOS .command, Windows .bat, Linux .sh) and produces release archives.
"""

import os
import sys
import shutil
import glob
import subprocess

def find_firefox_driver():
    possible_paths = [
        os.path.expanduser("~/Library/Caches/ms-playwright/firefox*"),
        os.path.expanduser("~/.cache/ms-playwright/firefox*"),
        os.path.expanduser("~/AppData/Local/ms-playwright/firefox*")
    ]
    for pattern in possible_paths:
        matches = glob.glob(pattern)
        if matches:
            return matches[0]
    return None

def create_launchers(dist_dir):
    # 1. macOS 1-Click Shell Launcher (.command)
    mac_cmd = os.path.join(dist_dir, "Launch Hermes.command")
    mac_content = """#!/usr/bin/env bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

echo "======================================================="
echo "  ⚡ Launching HERMES US Courier Privacy Tracker...   "
echo "======================================================="

./hermes --web --port 8090
"""
    with open(mac_cmd, "w") as f:
        f.write(mac_content)
    os.chmod(mac_cmd, 0o755)
    print(f"✓ Created macOS 1-Click launcher: {mac_cmd}")

    # 2. Windows 1-Click Launcher (.bat)
    win_bat = os.path.join(dist_dir, "Launch Hermes.bat")
    win_content = """@echo off
title HERMES US Courier Privacy Tracker
echo =======================================================
echo   ⚡ Launching HERMES US Courier Privacy Tracker...   
echo =======================================================
cd /d "%~dp0"
poseidon-us.exe --web --port 8090
"""
    with open(win_bat, "w") as f:
        f.write(win_content)
    print(f"✓ Created Windows 1-Click launcher: {win_bat}")

    # 3. Linux 1-Click Launcher (.sh)
    linux_sh = os.path.join(dist_dir, "Launch Hermes.sh")
    linux_content = """#!/usr/bin/env bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

echo "======================================================="
echo "  ⚡ Launching HERMES US Courier Privacy Tracker...   "
echo "======================================================="

./hermes --web --port 8090
"""
    with open(linux_sh, "w") as f:
        f.write(linux_content)
    os.chmod(linux_sh, 0o755)
    print(f"✓ Created Linux 1-Click launcher: {linux_sh}")

def build_hermes_standalone():
    print("=== HERMES US Courier Privacy Tracker Builder ===")
    
    firefox_path = find_firefox_driver()
    if not firefox_path:
        print("Error: Playwright Firefox browser binary not found. Please run 'playwright install firefox' first.")
        sys.exit(1)
        
    firefox_dirname = os.path.basename(firefox_path)
    print(f"✓ Found Playwright Firefox driver: {firefox_path}")
    
    # 1. Run PyInstaller
    sep = ";" if sys.platform.startswith("win") else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--name", "hermes",
        "--clean",
        "--add-data", f"config_hermes.json{sep}.",
        "--add-data", f"web/index_hermes.html{sep}web",
        "--hidden-import", "server_hermes",
        "--hidden-import", "tracker_hermes",
        "--collect-data", "fake_useragent",
        "--copy-metadata", "fake_useragent",
        "main_hermes.py"
    ]
    
    print("\nRunning PyInstaller build command...")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("\n✗ PyInstaller compilation failed.")
        sys.exit(result.returncode)
        
    # 2. Copy Playwright Firefox driver into bundle's playwright-browsers directory
    dist_dir = os.path.abspath("dist/hermes")
    target_browsers_dir = os.path.join(dist_dir, "playwright-browsers", firefox_dirname)
    
    print(f"\nBundling Playwright Firefox driver into standalone app...")
    if os.path.exists(target_browsers_dir):
        shutil.rmtree(target_browsers_dir)
    shutil.copytree(firefox_path, target_browsers_dir, symlinks=True)
    
    # 3. Create Cross-Platform Launchers
    create_launchers(dist_dir)
    
    # 4. Package Release Archives
    mac_zip = os.path.abspath("dist/hermes-mac-v1.0.zip")
    if os.path.exists(mac_zip):
        os.remove(mac_zip)
    print(f"\nPackaging macOS release zip: {mac_zip}")
    subprocess.run(["zip", "-q", "-r", mac_zip, "hermes"], cwd="dist")

    print("\n=======================================================")
    print(f"✓ HERMES BUILD & PACKAGING SUCCESSFUL!")
    print(f"Standalone App Directory: {dist_dir}")
    print(f"1-Click Shell Launcher:   {os.path.join(dist_dir, 'Launch Hermes.command')}")
    print(f"macOS Release Archive:    {mac_zip}")
    print("=======================================================")

if __name__ == "__main__":
    build_hermes_standalone()
