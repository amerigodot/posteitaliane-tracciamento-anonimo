#!/usr/bin/env python3
"""
Automated PyInstaller Standalone Build & Packaging Script for Poseidon.
Bundles Python logic, config.json, Playwright Firefox driver, 1-Click macOS Launchers (Poseidon.app & Launch Poseidon.command), and creates a shippable release zip.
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
    # 1. Create Launch Poseidon.command script
    cmd_file = os.path.join(dist_dir, "Launch Poseidon.command")
    cmd_content = """#!/usr/bin/env bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

echo "======================================================="
echo "  🌊 Launching Poseidon Privacy Tracker Web GUI...    "
echo "======================================================="

(sleep 1.5 && open "http://127.0.0.1:8080") &
./poseidon --web --port 8080
"""
    with open(cmd_file, "w") as f:
        f.write(cmd_content)
    os.chmod(cmd_file, 0o755)
    print(f"✓ Created 1-Click launcher: {cmd_file}")

    # 2. Compile native Poseidon.app (macOS only)
    if sys.platform.startswith("darwin"):
        app_path = os.path.join(dist_dir, "Poseidon.app")
        if os.path.exists(app_path):
            shutil.rmtree(app_path)
        osa_cmd = [
            "osacompile", "-o", app_path, "-e",
            'set appPath to POSIX path of (path to me)\n'
            'set parentDir to do shell script "dirname " & quoted form of appPath\n'
            'do shell script "cd " & quoted form of parentDir & " && (sleep 1.5 && open http://127.0.0.1:8080) & ./poseidon --web --port 8080 > /dev/null 2>&1 &"'
        ]
        res = subprocess.run(osa_cmd)
        if res.returncode == 0:
            print(f"✓ Compiled native macOS App: {app_path}")

def build_standalone():
    print("=== Poseidon Standalone PyInstaller Builder ===")
    
    firefox_path = find_firefox_driver()
    if not firefox_path:
        print("Error: Playwright Firefox browser binary not found. Please run 'playwright install firefox' first.")
        sys.exit(1)
        
    firefox_dirname = os.path.basename(firefox_path)
    print(f"✓ Found Playwright Firefox driver: {firefox_path}")
    
    # 1. Run PyInstaller for Python core logic + config.json + web UI
    sep = ";" if sys.platform.startswith("win") else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--name", "poseidon",
        "--clean",
        "--add-data", f"config.json{sep}.",
        "--add-data", f"web/index.html{sep}web",
        "main.py"
    ]
    
    print("\nRunning PyInstaller build command...")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("\n✗ PyInstaller compilation failed.")
        sys.exit(result.returncode)
        
    # 2. Copy Playwright Firefox driver into bundle's playwright-browsers directory
    dist_dir = os.path.abspath("dist/poseidon")
    target_browsers_dir = os.path.join(dist_dir, "playwright-browsers", firefox_dirname)
    
    print(f"\nBundling Playwright Firefox driver into standalone app...")
    if os.path.exists(target_browsers_dir):
        shutil.rmtree(target_browsers_dir)
    shutil.copytree(firefox_path, target_browsers_dir, symlinks=True)
    
    # 3. Create 1-Click Launchers
    create_launchers(dist_dir)
    
    # 4. Create Shippable Zip Release
    zip_path = os.path.abspath("dist/poseidon-mac-v2.5.zip")
    if os.path.exists(zip_path):
        os.remove(zip_path)
        
    print(f"\nPackaging shippable release zip: {zip_path}")
    subprocess.run(["zip", "-q", "-r", zip_path, "poseidon"], cwd="dist")

    exe_name = "poseidon.exe" if sys.platform.startswith("win") else "poseidon"
    binary_path = os.path.join(dist_dir, exe_name)
    
    print("\n=======================================================")
    print(f"✓ BUILD & PACKAGING SUCCESSFUL!")
    print(f"Standalone App Directory:  {dist_dir}")
    print(f"Native macOS App Bundle:   {os.path.join(dist_dir, 'Poseidon.app')}")
    print(f"1-Click Shell Launcher:    {os.path.join(dist_dir, 'Launch Poseidon.command')}")
    print(f"Shippable Release Zip:     {zip_path}")
    print("=======================================================")

if __name__ == "__main__":
    build_standalone()
