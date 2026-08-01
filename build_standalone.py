#!/usr/bin/env python3
"""
Automated PyInstaller Standalone Build Script for Poseidon.
Bundles Python logic, config.json, and Playwright Firefox browser binary into a zero-dependency standalone application bundle.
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

def build_standalone():
    print("=== Poseidon Standalone PyInstaller Builder ===")
    
    firefox_path = find_firefox_driver()
    if not firefox_path:
        print("Error: Playwright Firefox browser binary not found. Please run 'playwright install firefox' first.")
        sys.exit(1)
        
    firefox_dirname = os.path.basename(firefox_path)
    print(f"✓ Found Playwright Firefox driver: {firefox_path}")
    
    # 1. Run PyInstaller for Python core logic + config.json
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
    print(" ".join(cmd))
    
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("\n✗ PyInstaller compilation failed.")
        sys.exit(result.returncode)
        
    # 2. Post-build step: Copy Playwright Firefox driver into bundle's playwright-browsers directory
    dist_dir = os.path.abspath("dist/poseidon")
    target_browsers_dir = os.path.join(dist_dir, "playwright-browsers", firefox_dirname)
    
    print(f"\nBundling Playwright Firefox driver into standalone app...")
    print(f"Copying: {firefox_path} -> {target_browsers_dir}")
    
    if os.path.exists(target_browsers_dir):
        shutil.rmtree(target_browsers_dir)
    shutil.copytree(firefox_path, target_browsers_dir, symlinks=True)
    
    exe_name = "poseidon.exe" if sys.platform.startswith("win") else "poseidon"
    binary_path = os.path.join(dist_dir, exe_name)
    
    print("\n=======================================================")
    print(f"✓ BUILD SUCCESSFUL!")
    print(f"Standalone Application Bundle: {dist_dir}")
    print(f"Executable Binary: {binary_path}")
    print("=======================================================")
    print("You can run your standalone executable with:")
    print(f"  {binary_path} <TRACKING_CODE>")

if __name__ == "__main__":
    build_standalone()
