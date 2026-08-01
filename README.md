# Poseidon - Privacy-Preserving Poste Italiane Tracker
# Poseidon - Tracciamento Poste Italiane Preservando la Privacy

[English](#english) | [Italiano](#italiano)

---

<a name="english"></a>
## 🇺🇸 English

**Poseidon** is a CLI tool designed to track parcels from **Poste Italiane** with maximum privacy and resilience. It mimics a real browser to bypass anti-bot protections and requires **no API keys or contracts**.

### Features

-   **Browser Mimicry**: Uses [Playwright](https://playwright.dev/) to render pages exactly like a standard user, bypassing simple bot detection.
-   **Tor Integration**: Optional SOCKS5 proxy support to route traffic through the Tor network for anonymity.
-   **Dynamic Configuration**: Selectors are stored in `config.json`, allowing you to fix the tool if Poste Italiane changes their site structure without touching the code.
-   **No Contracts**: Pure web scraping, no official API access needed.

### Installation

1.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

2.  **Install Browsers**:
    ```bash
    playwright install firefox
    ```


### Detailed Setup (macOS)

#### 1. Install & Configure Tor
To enable anonymous tracking, you must have Tor running as a background service.

**Install via Homebrew:**
```bash
brew install tor
```

**Configure Port:**
Ensure Tor is listening on port 9050. Edit the configuration file:
```bash
# Intel Mac
nano /usr/local/etc/tor/torcc
# Apple Silicon (M1/M2/M3)
nano /opt/homebrew/etc/tor/torcc
```
Add or uncomment:
`SocksPort 9050`

Restart the service:
```bash
brew services restart tor
```

**Verify Port 9050:**
Tor defaults to opening a SOCKS5 proxy on port `9050`. You can verify it's listening:
```bash
lsof -i :9050
```
*If you see `tor` in the COMMAND column, you are ready.*

#### 2. Clear Trace
To maintain local privacy, delete your terminal command history after use so the tracking code isn't saved in your shell logs.

```bash
# Clear the history file and current session
```bash
# Purge the history for the current session (clean exit)
history -p
```

### Usage

#### Basic Tracking
```bash
python main.py <TRACKING_CODE>
```
*Supports Poste Italiane, InPost, BRT (Bartolini), and GLS Italy. The carrier is automatically detected based on the tracking code format (24-digit numeric for InPost, 14-digit numeric for BRT, alphanumeric starting with letters for GLS, otherwise Poste Italiane).*

#### Explicit Carrier Selection
You can force a specific carrier using the `--carrier` flag (`poste`, `inpost`, `brt`, `gls`, `auto`):
```bash
python main.py <TRACKING_CODE> --carrier brt
python main.py <TRACKING_CODE> --carrier gls
python main.py <TRACKING_CODE> --carrier inpost
python main.py <TRACKING_CODE> --carrier poste
```

#### Anonymized Tracking (Requires Tor)
Ensure Tor is running locally (default port 9050).
```bash
python main.py <TRACKING_CODE> --tor
```

### Configuration & Updates

If Poste Italiane updates their website (e.g., changing HTML IDs or classes), the tool might fail. You can fix it by updating `config.json`:

1.  Open the tracking page in your browser.
2.  Inspect the input field and search button.
3.  Update the `selectors` in `config.json` with the new CSS selectors.

---

<a name="italiano"></a>
## 🇮🇹 Italiano

**Poseidon** è uno strumento CLI (a riga di comando) progettato per tracciare pacchi di **Poste Italiane** con la massima privacy e resilienza. Imita un browser reale per aggirare le protezioni anti-bot e **non richiede chiavi API o contratti**.

### Funzionalità

-   **Imitazione Browser**: Utilizza [Playwright](https://playwright.dev/) per renderizzare le pagine esattamente come farebbe un utente standard, aggirando i rilevamenti bot di base.
-   **Integrazione Tor**: Supporto opzionale per proxy SOCKS5 per instradare il traffico attraverso la rete Tor per l'anonimato.
-   **Configurazione Dinamica**: I selettori sono memorizzati in `config.json`, permettendoti di riparare lo strumento se Poste Italiane cambia la struttura del sito, senza toccare il codice.
-   **Nessun Contratto**: Puro web scraping, nessun accesso API ufficiale necessario.

### Installazione

1.  **Installare le Dipendenze**:
    ```bash
    pip install -r requirements.txt
    ```

2.  **Installare i Browser**:
    ```bash
    playwright install firefox
    ```


### Configurazione Dettagliata (macOS)

#### 1. Installare e Configurare Tor
Per abilitare il tracciamento anonimo, Tor deve essere attivo in background.

**Installare via Homebrew:**
```bash
brew install tor
```

**Configurare la Porta:**
Assicurati che Tor sia in ascolto sulla porta 9050. Modifica il file di configurazione:
```bash
# Intel Mac
nano /usr/local/etc/tor/torcc
# Apple Silicon (M1/M2/M3)
nano /opt/homebrew/etc/tor/torcc
```
Aggiungi o decommenta:
`SocksPort 9050`

Riavvia il servizio:
```bash
brew services restart tor
```

**Verificare la Porta 9050:**
Tor apre di default un proxy SOCKS5 sulla porta `9050`. Puoi verificare che sia in ascolto con:
```bash
lsof -i :9050
```
*Se vedi `tor` nella colonna COMMAND, sei pronto.*

#### 2. Cancellare le Tracce
Per mantenere la privacy locale, cancella la cronologia del terminale dopo l'uso, così il codice di tracciamento non rimane nei log.

```bash
# Pulisci il file cronologia e la sessione corrente
```bash
# Epurare la cronologia della sessione corrente (uscita pulita)
history -p
```

### Utilizzo

#### Tracciamento Base
```bash
python main.py <CODICE_TRACCIAMENTO>
```
*Supporta Poste Italiane, InPost, BRT (Bartolini) e GLS Italy. Il corriere viene rilevato automaticamente in base al formato (codice numerico a 24 cifre per InPost, 14 cifre per BRT, alfanumerico con lettere per GLS, altrimenti Poste Italiane).*

#### Selezione Esplicita del Corriere
Puoi forzare un corriere specifico utilizzando il flag `--carrier` (`poste`, `inpost`, `brt`, `gls`, `auto`):
```bash
python main.py <CODICE_TRACCIAMENTO> --carrier brt
python main.py <CODICE_TRACCIAMENTO> --carrier gls
python main.py <CODICE_TRACCIAMENTO> --carrier inpost
python main.py <CODICE_TRACCIAMENTO> --carrier poste
```

#### Tracciamento Anonimo (Richiede Tor)
Assicurati che Tor sia in esecuzione localmente (porta predefinita 9050).
```bash
python main.py <CODICE_TRACCIAMENTO> --tor
```

### Configurazione & Aggiornamenti

Se Poste Italiane aggiorna il sito web (es. cambiando ID HTML o classi), lo strumento potrebbe smettere di funzionare. Puoi sistemarlo aggiornando `config.json`:

1.  Apri la pagina di tracciamento nel tuo browser.
2.  Ispeziona il campo di input e il pulsante di ricerca.
3.  Aggiorna i `selectors` in `config.json` con i nuovi selettori CSS.

---

## Privacy Notes / Note sulla Privacy

-   **Tor**: Using/Usando `--tor` routes traffic through `127.0.0.1:9050`. Ensure your local Tor service is active.
-   **Fingerprinting**: The tool uses a generic User-Agent to blend in. / Lo strumento usa uno User-Agent generico per confondersi nel traffico.
-   **Logs**: Minimal internal logging. Errors are displayed in the console. / Log interni minimi. Gli errori sono mostrati nella console.

## Disclaimer

This tool is for educational and personal use only. Use responsibly and respect the service provider's terms of use.
Questo strumento è solo per uso educativo e personale. Usalo responsabilmente e rispetta i termini d'uso del fornitore del servizio.
