# ⚡ HERMES - US Courier Privacy Tracker
> **Untraceable US Parcel Intelligence // USPS • FedEx • UPS • DHL Express**

Welcome to **HERMES** — the local, privacy-first tracking dashboard for US courier shipments. Designed for security researchers, privacy enthusiasts, e-commerce sellers, and privacy-conscious buyers who demand full control over their parcel data without central servers, accounts, or telemetry.

---

## 🛍️ Digital Marketplace Sales Listing Copy

### Headline
**Stop Data-Mining Your Online Shopping. Track USPS, FedEx, UPS & DHL 100% Anonymously.**

### Subheadline
*Zero Accounts. Zero Telemetry. 100% Local Execution. One-Time Purchase.*

### Description
Every time you enter a tracking number on a courier website, big tech aggregators log your IP address, physical location, and parcel habits to build consumer profiles.

**HERMES** is a zero-dependency, local-first desktop application that runs directly on your machine. Query USPS, FedEx, UPS, and DHL Express without revealing your identity or location.

### Why Buyers Choose HERMES:
- 🛡️ **100% Local & Privacy-Preserving**: No accounts, no API keys, no central servers.
- 🧅 **Built-in Tor Anonymity**: Optional 1-click SOCKS5 proxy routing masks your IP address behind Tor exit nodes.
- ⚡ **Smart Auto-Detection**: Paste any tracking code — Hermes instantly recognizes whether it's USPS, FedEx, UPS, or DHL.
- 💻 **Modern Cyberpunk Web Dashboard**: Instant visual stepper timeline with 0% idle CPU and dark-mode terminal aesthetics.
- 💰 **One-Time Purchase ($29)**: Pay once, own it forever. Zero subscriptions, zero hidden fees.

---

## 📖 Technical How-To Guide for Buyers

### 1. Quick Start & Launch

#### macOS
1. Extract `hermes-mac-v1.0.zip`.
2. Double-click **`Launch Hermes.command`**.
3. Your default web browser will automatically open to `http://127.0.0.1:8090`.

#### Windows
1. Extract `hermes-win-v1.0.zip`.
2. Double-click **`Launch Hermes.bat`**.
3. Your browser will automatically open to `http://127.0.0.1:8090`.

#### Linux
1. Extract `hermes-linux-v1.0.tar.gz`.
2. Open terminal and run `./Launch Hermes.sh` (or `./hermes`).
3. Open `http://127.0.0.1:8090` in your browser.

---

### 2. Command-Line Interface (CLI) Usage

HERMES can also be used directly from your terminal or integrated into automated scripts:

```bash
# Auto-detect carrier and track
./hermes 1Z9999999999999999

# Explicitly specify carrier and route through Tor
./hermes 9400111202555812345678 --carrier usps --tor

# Launch local Web Dashboard on custom port
./hermes --web --port 8090
```

---

### 3. Setting Up Tor Anonymity (Optional)

If you enable **"Route via Tor"** in the Hermes dashboard, traffic will be proxied through SOCKS5 port `127.0.0.1:9050` (or `9150`).

#### How to start Tor service:
- **macOS (Homebrew)**:
  ```bash
  brew install tor
  brew services start tor
  ```
- **Windows / Linux (Tor Browser)**:
  - Simply open **Tor Browser** in the background (it automatically opens SOCKS5 proxy on port `9150` or `9050`).
- **Linux (Daemon)**:
  ```bash
  sudo apt install tor
  sudo systemctl start tor
  ```

*Note: If local Tor is offline when toggled ON, Hermes displays a clear, step-by-step diagnostic card rather than crashing.*

---

## 🔧 Technical Specifications & Troubleshooting

| Feature | Specification |
|---|---|
| **Supported Carriers** | USPS, FedEx, UPS, DHL Express |
| **Runtime Architecture** | Standalone PyInstaller Bundle (Python 3.13 + Playwright Firefox) |
| **Idle Resource Usage** | 0% CPU, < 15 MB RAM |
| **Proxy Protocol** | SOCKS5 (`socks5://127.0.0.1:9050`) |
| **Local Web GUI Port** | Default: `8090` (Configurable via `--port`) |

---

## 📜 Licensing & One-Time Sale Terms
- **License**: Commercial Single User License.
- **Updates**: Lifetime maintenance updates for site selector shifts.
- **Support**: Direct email / GitHub issue support for buyers.
