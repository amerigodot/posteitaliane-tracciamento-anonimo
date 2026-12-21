# Poseidon & HERMES - Untraceable Parcel Intelligence Engine
> **Privacy-Preserving Parcel Tracking for IT & US Shipping Carriers**

[English](#english) | [Italiano](#italiano)

---

<a name="english"></a>
## 🇺🇸 English

**Poseidon & HERMES** are zero-dependency, local-first parcel intelligence applications engineered for total privacy. They render web pages, query carrier REST APIs, and mimic authentic browser sessions with **no central servers, no accounts, no API keys, and no telemetry**.

### 🌟 Key Features & Product Editions

- 🛡️ **100% Local & Privacy-Preserving**: Runs completely on your machine. Your IP address and parcel numbers never pass through third-party servers.
- 📦 **Dual Market Editions**:
  - **Poseidon (IT Edition)**: Supports **Poste Italiane**, **InPost**, **BRT (Bartolini)**, and **GLS Italy**.
  - **HERMES (US Market Edition)**: Supports **USPS (United States Postal Service)**, **FedEx**, **UPS (United Parcel Service)**, and **DHL Express**.
- 🔍 **Smart Courier Auto-Detection**: Instant regex-based auto-recognition of tracking number formats (e.g. 24-digit InPost, 14-digit BRT, 18-char UPS `1Z...`, 10-digit DHL, 22-digit USPS).
- 💻 **Cyberpunk Web GUI Dashboard**: Embedded dark-mode interactive web interface with glowing Speed-font ASCII terminal header, live carrier badge, Tor exit node IP badge, and visual timeline stepper.
- 🚀 **1-Click Standalone Launchers**: Pre-compiled zero-dependency executables featuring 1-click double-click launchers (`Launch Poseidon.command`, `Launch Hermes.command`, `Launch Hermes.bat`) that automatically open your default browser with **0 macOS TCC permission popups**.
- 🧅 **Built-in Tor Anonymity & Diagnostics**: Optional 1-click SOCKS5 proxy routing (`127.0.0.1:9050`). Features pre-flight exit node IP verification and automated diagnostic guidance if the local Tor service is offline.
- 🛡️ **Embedded Config Resiliency**: Multi-candidate path resolver with in-memory fallback (`DEFAULT_CONFIG` / `DEFAULT_HERMES_CONFIG`) ensuring zero crashes even if external config files are moved or missing.

---

### 🚀 Quick Start (Standalone Packages)

No Python or browser installation required! Simply run the release bundle for your system:

#### 1. Poseidon (IT Edition)
- **Launch Web Dashboard**: Double-click `Launch Poseidon.command` (or run `./poseidon --web`).
- **CLI Mode**: `./poseidon <TRACKING_CODE> [--tor]`

#### 2. HERMES (US Edition)
- **Launch Web Dashboard**: Double-click `Launch Hermes.command` (macOS) / `Launch Hermes.bat` (Windows) / `Launch Hermes.sh` (Linux).
- **CLI Mode**: `./hermes <US_TRACKING_CODE> [--tor]`

---

### 💻 Developer Installation & Setup

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Install Playwright Browser Driver**:
   ```bash
   playwright install firefox
   ```

3. **Run Web GUI Server**:
   ```bash
   # Poseidon IT Server (Port 8080)
   python3 server.py --port 8080

   # HERMES US Server (Port 8090)
   python3 server_hermes.py --port 8090
   ```

4. **Run CLI Mode**:
   ```bash
   python3 main.py AN660399285 --tor
   python3 main_hermes.py 1Z9999999999999999 --carrier ups
   ```

---

### 🧅 Tor Integration & Troubleshooting

To route tracking queries through the Tor network:

1. **Start Local Tor Service**:
   - **macOS**: `brew install tor && brew services start tor`
   - **Windows / Linux**: Launch **Tor Browser** (opens SOCKS5 proxy on `127.0.0.1:9050` or `9150`) or run `sudo systemctl start tor`.

2. **Verify Proxy**:
   Tor listens on port `9050`. Poseidon & HERMES perform automated pre-flight checks against `check.torproject.org` to confirm exit node IP badges.

---

### 🛠️ Building Standalone Distribution Executables

To package the project into zero-dependency release ZIPs with 1-click launchers:

```bash
# Build Poseidon IT Standalone
python3 build_standalone.py

# Build HERMES US Standalone
python3 build_standalone_hermes.py
```
Output archives are saved to `dist/poseidon-mac-v2.5.zip` and `dist/hermes-mac-v1.0.zip`.

---

<a name="italiano"></a>
## 🇮🇹 Italiano

**Poseidon & HERMES** sono applicazioni di tracciamento pacchi locali e prive di dipendenze, progettate per la massima privacy. Renderizzano pagine web, interrogano API REST dei corrieri e imitano sessioni di navigazione reali **senza server centrali, senza account, senza chiavi API e senza telemetria**.

### 🌟 Caratteristiche Principali

- 🛡️ **100% Locale e Riservato**: Esecuzione completamente locale sul tuo computer. Il tuo indirizzo IP e i codici di tracciamento non passano mai da server terzi.
- 📦 **Edizioni di Mercato**:
  - **Poseidon (Edizione IT)**: Supporta **Poste Italiane**, **InPost**, **BRT (Bartolini)** e **GLS Italy**.
  - **HERMES (Edizione USA)**: Supporta **USPS**, **FedEx**, **UPS** e **DHL Express**.
- 🔍 **Rilevamento Automatico Corriere**: Riconoscimento istantaneo basato su regex per tutti i formati (es. 24 cifre InPost, 14 cifre BRT, 18 caratteri UPS `1Z...`, 10 cifre DHL, 22 cifre USPS).
- 💻 **Dashboard Web Cyberpunk**: Interfaccia web interattiva in dark-mode con intestazione ASCII in font Speed, badge corriere dal vivo, verifica IP nodo di uscita Tor e cronologia visuale a fasi.
- 🚀 **Lanciatori Standalone 1-Click**: Eseguibili pre-compilati senza dipendenze dotati di lanciatori con doppio clic (`Launch Poseidon.command`, `Launch Hermes.command`) che aprono automaticamente il browser predefinito **senza popup di autorizzazione TCC su macOS**.
- 🧅 **Anonimato Tor Integrato**: Instradamento proxy SOCKS5 opzionale (`127.0.0.1:9050`) con verifica dell'IP del nodo di uscita e diagnostica automatica in caso di servizio Tor offline.

---

## ⚖️ Disclaimer

This tool is designed for personal privacy preservation and security research. Use responsibly in compliance with carrier terms of service.
Questo strumento è progettato per la tutela della privacy personale e la ricerca sulla sicurezza. Utilizzare responsabilmente nel rispetto dei termini di servizio dei corrieri.

---

## 📜 License & Commercial Distribution

- **Source Code (Non-Commercial):** Licensed under the [PolyForm Noncommercial License 1.0.0](./LICENSE) (`PolyForm-Noncommercial-1.0.0`). Personal privacy preservation, academic study, and non-commercial security research are permitted.
- **Commercial Single-User Desktop Editions (HERMES / Poseidon Standalone):** Commercial use and pre-built standalone distributions (`MARKETPLACE.md`) are governed separately by a Commercial Single-User License from Amerigo Di Maria. See [NOTICE](./NOTICE) for commercial licensing terms and bundled open-source runtime attributions (PyInstaller Bootloader Exception, Playwright Apache-2.0, Mozilla Firefox MPL-2.0).
