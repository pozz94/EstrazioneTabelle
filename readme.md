# PDF Table Extractor — Visual Tool

A desktop app (Tauri shell + Python/Flask backend) to visually select crop regions across PDF pages and export table data to Excel or the clipboard.

## Architecture

```
src/
  processing/      Python Flask backend (PyInstaller bundle)
    app.py         Flask routes: /config, /page-image, /extract, /extract-tsv, /save-csv
    main.py        Entry point: spawns Flask, opens Tauri window
    build.spec     PyInstaller spec
  shell/           Tauri v2 shell
    ui/app.html    Single-page UI (vanilla JS + Canvas)
    src-tauri/     Rust/Tauri project
build.py           Build script
requirements.txt   Python dependencies
```

## Dev setup

```bash
pip install -r requirements.txt
```

Requires Node.js + Rust toolchain for Tauri (`cargo`, `npm`).

Run the backend directly for browser-based testing:

```bash
python src/processing/app.py --pdf yourfile.pdf
# Then open http://localhost:5050/app.html in a browser
```

Or launch the full Tauri app in dev mode:

```bash
cd src/shell
npm run tauri dev
```

## Build

```bash
python build.py             # full build: PyInstaller backend + Tauri shell → dist/
python build.py --backend   # rebuild PyInstaller backend only → dist/backend/
python build.py --tauri     # rebuild Tauri shell only → dist/PDFTableExtractor.exe
```

Output layout:

```
dist/
  PDFTableExtractor.exe   ← Tauri shell
  LEGGIMI.md
  backend/
    PDFTableExtractor.exe ← PyInstaller bundle
    _internal/
```

## How to use

1. **Open a PDF** — drag and drop or click **Apri PDF** in the header
2. **Scroll through pages** in the main area (all pages stacked vertically); the sidebar highlights the page under the cursor
3. **Draw a crop rectangle** on a page to define the region to extract (drag with mouse)
   - Coordinates can also be typed manually in the right panel
   - Hover shows live PDF-point coordinates
4. **Check pages** to include in the export
5. **Export options:**
   - **Salva come Excel** — saves `.xlsx` with one sheet per page, columns auto-fitted to content
   - **Salva come CSV** — saves comma-separated text
   - **Copia negli appunti** — copies tab-separated values (TSV) to clipboard for pasting directly into Excel; also available via **Ctrl+C** (when a crop is active) or **right-click → Copia negli appunti (TSV)**
6. **Tune tolerances** if needed:
   - **Y tolerance**: vertical grouping threshold for rows
   - **X tolerance**: horizontal threshold for merging characters into words
   - **Larghezza min. gap** / **Copertura max**: column-separator detection parameters

## Dependencies

| Package | Purpose |
|---|---|
| flask | HTTP backend |
| flask-cors | CORS for Tauri's `http://tauri.localhost` origin |
| pymupdf | PDF rendering + character extraction |
| pdfplumber | Table extraction fallback |
| pandas | DataFrame handling |
| openpyxl | Excel export |
| pyinstaller | Bundle Python backend as standalone exe |
