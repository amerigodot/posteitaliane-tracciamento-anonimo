#!/usr/bin/env python3
"""
Automated Cross-Platform PyInstaller Standalone Builder & Packager for HERMES.
Generates a clean distribution directory where the primary Standalone binary is highlighted in the root,
and supporting bundle files are neatly organized into internal/.
"""

import os
import sys
import shutil
import subprocess

def build_hermes_standalone():
    print("=== HERMES US Courier Privacy Tracker Builder (Lightweight Engine) ===")
    
    dist_dir = os.path.abspath("dist/hermes")
    if os.path.exists(dist_dir):
        shutil.rmtree(dist_dir)

    sep = ";" if sys.platform.startswith("win") else ":"
    common_args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--add-data", f"config_hermes.json{sep}.",
        "--add-data", f"web/index_hermes.html{sep}web",
        "--hidden-import", "server_hermes",
        "--hidden-import", "tracker_hermes",
        "--collect-all", "curl_cffi",
        "--collect-data", "fake_useragent",
        "--copy-metadata", "fake_useragent",
        "--exclude-module", "tkinter",
        "--exclude-module", "tcl",
        "--exclude-module", "tk",
        "--exclude-module", "unittest",
        "--exclude-module", "pydoc",
        "--exclude-module", "pdb",
        "--exclude-module", "matplotlib",
        "--exclude-module", "PIL",
        "--exclude-module", "Pillow",
        "--exclude-module", "lxml",
        "--exclude-module", "jedi",
        "--exclude-module", "numpy",
        "--exclude-module", "Cython",
        "--exclude-module", "zmq",
        "--exclude-module", "scipy",
        "--exclude-module", "pandas",
        "--exclude-module", "IPython",
        "--exclude-module", "traitlets"
    ]

    # 1. Build Onedir Bundle into temp folder
    temp_onedir = os.path.abspath("dist/hermes_bundle")
    if os.path.exists(temp_onedir):
        shutil.rmtree(temp_onedir)
        
    cmd_onedir = common_args + ["--onedir", "--name", "hermes_bundle", "main_hermes.py"]
    print("\n[1/2] Compiling Hermes Directory Bundle...")
    res1 = subprocess.run(cmd_onedir)
    if res1.returncode != 0:
        print("\n✗ Directory bundle compilation failed.")
        sys.exit(res1.returncode)

    # 2. Build Single File Standalone Binary
    cmd_onefile = common_args + ["--onefile", "--name", "Hermes-Standalone", "main_hermes.py"]
    print("\n[2/2] Compiling Hermes Single-File Executable...")
    res2 = subprocess.run(cmd_onefile)
    if res2.returncode != 0:
        print("\n✗ Single-file compilation failed.")
        sys.exit(res2.returncode)

    # 3. Assemble Clean Distribution Layout
    os.makedirs(dist_dir, exist_ok=True)
    internal_dir = os.path.join(dist_dir, "internal")
    os.makedirs(internal_dir, exist_ok=True)

    # Move single-file binary to ROOT of dist/hermes/
    single_name = "Hermes-Standalone.exe" if sys.platform.startswith("win") else "Hermes-Standalone"
    single_src = os.path.join("dist", single_name)
    single_dest = os.path.join(dist_dir, single_name)
    if os.path.exists(single_src):
        shutil.move(single_src, single_dest)
        os.chmod(single_dest, 0o755)

    # Move onedir contents into dist/hermes/internal/
    if os.path.exists(temp_onedir):
        for item in os.listdir(temp_onedir):
            s = os.path.join(temp_onedir, item)
            d = os.path.join(internal_dir, item)
            if os.path.exists(d):
                if os.path.isdir(d): shutil.rmtree(d)
                else: os.remove(d)
            shutil.move(s, d)
        shutil.rmtree(temp_onedir)

    # 4. Create 1-Click Launchers in Root
    mac_cmd = os.path.join(dist_dir, "Launch Hermes.command")
    mac_content = """#!/usr/bin/env bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

# Automatically bypass macOS Gatekeeper Quarantine from downloaded zip
xattr -dr com.apple.quarantine "$DIR" 2>/dev/null || true
chmod -R +x "$DIR" 2>/dev/null || true

echo "======================================================="
echo "  ⚡ Launching HERMES US Courier Privacy Tracker...   "
echo "======================================================="

if [ -f "./Hermes-Standalone" ]; then
    exec "./Hermes-Standalone" --web --port 8090
elif [ -f "./Hermes-Standalone.exe" ]; then
    exec "./Hermes-Standalone.exe" --web --port 8090
elif [ -f "./internal/hermes_bundle" ]; then
    exec "./internal/hermes_bundle" --web --port 8090
else
    echo "[ERROR] Hermes executable binary not found."
    read -p "Press Enter to exit..."
fi
"""
    with open(mac_cmd, "w") as f:
        f.write(mac_content)
    os.chmod(mac_cmd, 0o755)

    # Create helper scripts in internal/
    win_bat = os.path.join(internal_dir, "Launch Hermes.bat")
    win_content = """@echo off
cd /d "%~dp0\\.."
if exist "Hermes-Standalone.exe" (
    Hermes-Standalone.exe --web --port 8090
) else (
    Hermes-Standalone --web --port 8090
)
"""
    with open(win_bat, "w") as f:
        f.write(win_content)
        
    linux_sh = os.path.join(internal_dir, "Launch Hermes.sh")
    linux_content = """#!/usr/bin/env bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." && pwd )"
cd "$DIR"
if [ -f "./Hermes-Standalone" ]; then
    "./Hermes-Standalone" --web --port 8090
else
    "./Hermes-Standalone.exe" --web --port 8090
fi
"""
    with open(linux_sh, "w") as f:
        f.write(linux_content)
    os.chmod(linux_sh, 0o755)

    # 5. Package Release Archives
    mac_zip = os.path.abspath("dist/hermes-mac-v1.0.zip")
    if os.path.exists(mac_zip):
        os.remove(mac_zip)
    print(f"\nPackaging macOS release zip: {mac_zip}")
    subprocess.run(["zip", "-q", "-r", mac_zip, "hermes"], cwd="dist")

    print("\n=======================================================")
    print(f"✓ HERMES PACKAGING SUCCESSFUL!")
    print(f"Highlighted Standalone Binary: {single_dest}")
    print(f"1-Click macOS Launcher:        {mac_cmd}")
    print(f"Internal Auxiliary Folder:     {internal_dir}")
    print(f"Shippable Release Zip:         {mac_zip}")
    print("=======================================================")

if __name__ == "__main__":
    build_hermes_standalone()
