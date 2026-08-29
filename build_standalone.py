#!/usr/bin/env python3
"""
Automated PyInstaller Standalone Build & Packaging Script for Poseidon.
Generates a clean distribution directory where the primary Standalone binary is highlighted in the root,
and supporting bundle files are neatly organized into internal/.
"""

import os
import sys
import shutil
import subprocess

def build_standalone():
    print("=== Poseidon Standalone PyInstaller Builder (Lightweight Engine) ===")
    
    dist_dir = os.path.abspath("dist/poseidon")
    if os.path.exists(dist_dir):
        shutil.rmtree(dist_dir)

    sep = ";" if sys.platform.startswith("win") else ":"
    common_args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--add-data", f"config.json{sep}.",
        "--add-data", f"web/index.html{sep}web",
        "--hidden-import", "server",
        "--hidden-import", "tracker",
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
    temp_onedir = os.path.abspath("dist/poseidon_bundle")
    if os.path.exists(temp_onedir):
        shutil.rmtree(temp_onedir)
        
    cmd_onedir = common_args + ["--onedir", "--name", "poseidon_bundle", "main.py"]
    print("\n[1/2] Compiling Poseidon Directory Bundle...")
    res1 = subprocess.run(cmd_onedir)
    if res1.returncode != 0:
        print("\n✗ Directory bundle compilation failed.")
        sys.exit(res1.returncode)

    # 2. Build Single File Standalone Binary
    cmd_onefile = common_args + ["--onefile", "--name", "Poseidon-Standalone", "main.py"]
    print("\n[2/2] Compiling Poseidon Single-File Executable...")
    res2 = subprocess.run(cmd_onefile)
    if res2.returncode != 0:
        print("\n✗ Single-file compilation failed.")
        sys.exit(res2.returncode)

    # 3. Assemble Clean Distribution Layout
    os.makedirs(dist_dir, exist_ok=True)
    internal_dir = os.path.join(dist_dir, "internal")
    os.makedirs(internal_dir, exist_ok=True)

    # Move single-file binary to ROOT of dist/poseidon/
    single_name = "Poseidon-Standalone.exe" if sys.platform.startswith("win") else "Poseidon-Standalone"
    single_src = os.path.join("dist", single_name)
    single_dest = os.path.join(dist_dir, single_name)
    if os.path.exists(single_src):
        shutil.move(single_src, single_dest)
        os.chmod(single_dest, 0o755)

    # Move onedir contents into dist/poseidon/internal/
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
    mac_cmd = os.path.join(dist_dir, "Launch Poseidon.command")
    mac_content = """#!/usr/bin/env bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

# Automatically bypass macOS Gatekeeper Quarantine from downloaded zip
xattr -dr com.apple.quarantine "$DIR" 2>/dev/null || true
chmod -R +x "$DIR" 2>/dev/null || true

echo "======================================================="
echo "  🌊 Launching Poseidon Privacy Tracker Web GUI...    "
echo "======================================================="

if [ -f "./Poseidon-Standalone" ]; then
    exec "./Poseidon-Standalone" --web --port 8080
elif [ -f "./Poseidon-Standalone.exe" ]; then
    exec "./Poseidon-Standalone.exe" --web --port 8080
elif [ -f "./internal/poseidon_bundle" ]; then
    exec "./internal/poseidon_bundle" --web --port 8080
else
    echo "[ERROR] Poseidon executable binary not found."
    read -p "Press Enter to exit..."
fi
"""
    with open(mac_cmd, "w") as f:
        f.write(mac_content)
    os.chmod(mac_cmd, 0o755)

    # Create helper scripts in internal/
    win_bat = os.path.join(internal_dir, "Launch Poseidon.bat")
    win_content = """@echo off
cd /d "%~dp0\\.."
if exist "Poseidon-Standalone.exe" (
    Poseidon-Standalone.exe --web --port 8080
) else (
    Poseidon-Standalone --web --port 8080
)
"""
    with open(win_bat, "w") as f:
        f.write(win_content)
        
    linux_sh = os.path.join(internal_dir, "Launch Poseidon.sh")
    linux_content = """#!/usr/bin/env bash
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." && pwd )"
cd "$DIR"
if [ -f "./Poseidon-Standalone" ]; then
    "./Poseidon-Standalone" --web --port 8080
else
    "./Poseidon-Standalone.exe" --web --port 8080
fi
"""
    with open(linux_sh, "w") as f:
        f.write(linux_content)
    os.chmod(linux_sh, 0o755)

    # 5. Package Release Archives
    zip_path = os.path.abspath("dist/poseidon-mac-v2.5.zip")
    if os.path.exists(zip_path):
        os.remove(zip_path)
        
    print(f"\nPackaging shippable release zip: {zip_path}")
    subprocess.run(["zip", "-q", "-r", zip_path, "poseidon"], cwd="dist")

    print("\n=======================================================")
    print(f"✓ POSEIDON PACKAGING SUCCESSFUL!")
    print(f"Highlighted Standalone Binary: {single_dest}")
    print(f"1-Click macOS Launcher:        {mac_cmd}")
    print(f"Internal Auxiliary Folder:     {internal_dir}")
    print(f"Shippable Release Zip:         {zip_path}")
    print("=======================================================")

if __name__ == "__main__":
    build_standalone()
