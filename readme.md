# PDF Table Extractor — Visual Tool

A local web app to visually select crop regions and pages from a PDF before extracting table data to Excel.

## Install

```bash
pip install flask pymupdf pdfplumber pandas openpyxl
```

## Run

```bash
# Auto-detects any .pdf in current directory
python app.py

# Or specify a file
python app.py --pdf yourfile.pdf
```

Then open **http://localhost:5050** in your browser.

## How to use

1. **Browse pages** in the left panel — click any page to preview it
2. **Draw a crop rectangle** on the page to define the region to extract (drag with mouse)
   - You can also type coordinates manually in the right panel
   - Coordinates are in PDF points (shown live as you hover)
3. **Check pages** you want to export using the checkboxes
4. **Tune tolerances** if needed:
   - **Y tolerance**: how many points difference still counts as the same row (increase if rows split, decrease if rows merge)
   - **X tolerance**: how close characters need to be to join as one word
5. Click **Extract & Download** → get an `.xlsx` with one sheet per page