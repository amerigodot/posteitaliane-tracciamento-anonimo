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

### Usage

#### Basic Tracking
```bash
python main.py <TRACKING_CODE>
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

### Utilizzo

#### Tracciamento Base
```bash
python main.py <CODICE_TRACCIAMENTO>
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
