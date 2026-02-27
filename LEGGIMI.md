# Estrattore Tabelle PDF

Applicazione desktop per estrarre tabelle da file PDF selezionando visualmente l'area di interesse.

---

## Installazione

Non richiede installazione. Copia la cartella `PDFTableExtractor` dove preferisci ed esegui `PDFTableExtractor.exe`.

---

## Utilizzo

### Modalità GUI (doppio clic)

1. **Apri un PDF** — trascina un file PDF nella finestra oppure clicca **Apri PDF** nell'intestazione.
2. **Sfoglia le pagine** — clicca su una pagina nella barra laterale sinistra per visualizzarla.
3. **Seleziona l'area** — tieni premuto il mouse e trascina sul documento per disegnare un rettangolo di ritaglio attorno alla tabella da estrarre. Le coordinate vengono aggiornate in tempo reale nel pannello destro e puoi modificarle anche manualmente.
4. **Esporta** — usa i pulsanti nel pannello destro:
   - **Salva come Excel** — apre una finestra di salvataggio e produce un file `.xlsx` con una colonna per ogni colonna rilevata nella tabella.
   - **Salva come CSV** — come sopra ma in formato testo separato da virgole.
5. **Cancella selezione** — rimuove il rettangolo di ritaglio corrente.

> Passare a un'altra pagina azzera automaticamente la selezione corrente.

### Modalità CLI (`--stdout`)

Utile per integrare lo strumento in pipeline o script:

```
PDFTableExtractor.exe [percorso_file.pdf] --stdout
```

- Se viene fornito un percorso, il PDF viene aperto automaticamente all'avvio.
- L'interfaccia grafica si apre normalmente: seleziona l'area e clicca **Conferma & Invia a stdout**.
- Il CSV viene scritto su `stdout`; la finestra si chiude automaticamente.

**Esempio di integrazione Python:**

```python
import subprocess, sys

result = subprocess.run(
    ["PDFTableExtractor.exe", "documento.pdf", "--stdout"],
    capture_output=True, text=True
)
print(result.stdout)  # CSV grezzo
```

---

## Parametri avanzati

Nel pannello destro sono disponibili quattro parametri che influenzano l'algoritmo di estrazione:

| Parametro | Default | Descrizione |
|---|---|---|
| **Tolleranza Y** | 3 | Distanza verticale (pt) entro cui caratteri vengono considerati sulla stessa riga |
| **Tolleranza X** | 5 | Distanza orizzontale (pt) entro cui parole adiacenti vengono unite in una cella |
| **Larghezza min. gap** | 6 | Spazio vuoto minimo (pt) tra colonne per riconoscere un separatore di colonna |
| **Copertura max** | 0.3 | Frazione massima della larghezza di un gap che può essere coperta da testo prima che il gap venga scartato come separatore |

Se la tabella estratta ha colonne sbagliate, prova ad aumentare **Larghezza min. gap** o abbassare **Copertura max**.

---

## Opzioni debug (icona ⚙)

Cliccando l'icona ingranaggio ⚙ in alto a destra si accede alle funzioni di diagnostica:

- **Esporta split parole** — salva un CSV con i dettagli interni delle parole rilevate e dei loro raggruppamenti, utile per capire perché una colonna viene riconosciuta male.
- **Mostra linee di split** — disegna sul documento le linee verticali dove l'algoritmo ha rilevato separatori di colonna.
- **Nascondi linee di split** — rimuove le linee di split dalla vista.

---

## Struttura della cartella

```
PDFTableExtractor/
├── PDFTableExtractor.exe   ← eseguibile principale
├── LEGGIMI.md              ← questo file
└── _internal/              ← librerie bundled (non modificare)
```

---

## Requisiti di sistema

- Windows 10 / 11 (64-bit)
- Microsoft Edge WebView2 Runtime (pre-installato su Windows 11; su Windows 10 scaricabile gratuitamente da Microsoft)

---

## Note tecniche

- Il PDF viene elaborato interamente in locale; nessun dato viene inviato in rete.
- L'estrazione utilizza **PyMuPDF** per il rendering e la lettura dei caratteri, e un algoritmo proprietario di raggruppamento per righe e colonne.
- In modalità CLI la console rimane visibile; in modalità GUI viene nascosta automaticamente.
