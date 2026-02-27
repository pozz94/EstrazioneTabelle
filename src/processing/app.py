from flask import Flask, request, jsonify
from flask_cors import CORS
import fitz  # pymupdf
import pdfplumber
import pandas as pd
import base64
import io
import os
import sys
import tempfile


def resource_path(relative_path):
    if getattr(sys, 'frozen', False):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


app = Flask(__name__)
CORS(app, origins=["http://tauri.localhost", "tauri://localhost"])

PDF_PATH = None
CLI_MODE = False
ZOOM = 1.5


def get_pdf_page_image(page_num):
    doc = fitz.open(PDF_PATH)
    page = doc[page_num]
    mat = fitz.Matrix(ZOOM, ZOOM)
    pix = page.get_pixmap(matrix=mat)
    img_bytes = pix.tobytes("png")
    doc.close()
    return base64.b64encode(img_bytes).decode(), pix.width, pix.height


def get_pdf_info():
    doc = fitz.open(PDF_PATH)
    count = doc.page_count
    pages_info = [{"width": doc[i].rect.width, "height": doc[i].rect.height}
                  for i in range(count)]
    doc.close()
    return count, pages_info


def get_unique_chars(page):
    seen = set()
    unique = []
    for ch in page.chars:
        key = (round(ch["x0"], 1), round(ch["top"], 1), ch["text"])
        if key not in seen:
            seen.add(key)
            unique.append(ch)
    return unique


def group_chars_into_rows(unique_chars, y_tolerance=3):
    rows = {}
    for ch in unique_chars:
        y = round(ch["top"] / y_tolerance) * y_tolerance
        rows.setdefault(y, []).append(ch)
    return sorted(rows.values(), key=lambda r: r[0]["top"])


def find_column_splits(row_chars, page_x0, page_x1, min_gap=6, min_coverage=0.3):
    width = int(page_x1 - page_x0) + 1
    coverage = [0] * width
    num_rows = len(row_chars)

    for row in row_chars:
        occupied = set()
        for ch in row:
            x0 = int(ch["x0"] - page_x0)
            x1 = int(ch["x1"] - page_x0)
            for x in range(max(0, x0), min(width, x1 + 1)):
                occupied.add(x)
        for x in occupied:
            coverage[x] += 1

    coverage_frac = [c / num_rows for c in coverage]

    gaps = []
    in_gap = False
    gap_start = 0
    for x, frac in enumerate(coverage_frac):
        if frac <= min_coverage and not in_gap:
            in_gap = True
            gap_start = x
        elif frac > min_coverage and in_gap:
            in_gap = False
            if x - gap_start >= min_gap:
                gaps.append((gap_start, x))
    if in_gap and width - gap_start >= min_gap:
        gaps.append((gap_start, width))

    if not gaps:
        return []

    num_cols = len(gaps) + 1
    alignments = []
    for i in range(num_cols):
        col_x0 = 0 if i == 0 else gaps[i - 1][1]
        col_x1 = gaps[i][0] if i < len(gaps) else width
        x0s, x1s = [], []
        for row in row_chars:
            for ch in row:
                cx0 = ch["x0"] - page_x0
                cx1 = ch["x1"] - page_x0
                if cx0 >= col_x0 - 2 and cx1 <= col_x1 + 2:
                    x0s.append(cx0)
                    x1s.append(cx1)
        if not x0s:
            alignments.append(False)
            continue
        mean_x0 = sum(x0s) / len(x0s)
        mean_x1 = sum(x1s) / len(x1s)
        var_x0 = sum((x - mean_x0) ** 2 for x in x0s) / len(x0s)
        var_x1 = sum((x - mean_x1) ** 2 for x in x1s) / len(x1s)
        alignments.append(var_x1 < var_x0)

    dirty = set()
    for row in row_chars:
        for ch in row:
            x0i = int(ch["x0"] - page_x0)
            x1i = int(ch["x1"] - page_x0)
            for x in range(x0i + 1, x1i):
                dirty.add(x)

    def find_clean_split(ideal_abs, gap_start, gap_end, min_clean=5):
        ideal_rel = int(ideal_abs - page_x0)

        def is_clean_run(x, half=min_clean // 2):
            return all(xx not in dirty for xx in range(x - half, x + half + 1)
                       if gap_start <= xx <= gap_end)

        for delta in range(0, (gap_end - gap_start) // 2 + 2):
            for candidate in [ideal_rel - delta, ideal_rel + delta]:
                if gap_start <= candidate <= gap_end and is_clean_run(candidate):
                    return page_x0 + candidate

        best_center, best_width = ideal_rel, 0
        run_start = None
        for x in range(gap_start, gap_end + 1):
            if x not in dirty:
                if run_start is None:
                    run_start = x
            else:
                if run_start is not None:
                    run_width = x - run_start
                    if run_width > best_width:
                        best_width = run_width
                        best_center = (run_start + x) // 2
                    run_start = None
        if run_start is not None:
            run_width = gap_end - run_start
            if run_width > best_width:
                best_center = (run_start + gap_end) // 2
        return page_x0 + best_center

    splits = []
    for i, (gap_start, gap_end) in enumerate(gaps):
        left_right  = alignments[i]
        right_right = alignments[i + 1]
        if left_right and right_right:
            splits.append(page_x0 + gap_end)
        elif not left_right and not right_right:
            splits.append(page_x0 + gap_start)
        else:
            ideal = page_x0 + (gap_start + gap_end) / 2
            splits.append(find_clean_split(ideal, gap_start, gap_end))

    return splits


def build_table(row_chars, splits, debug=False):
    num_cols = len(splits) + 1
    table = []
    for row in row_chars:
        buckets = [[] for _ in range(num_cols)]
        for ch in sorted(row, key=lambda c: c["x0"]):
            ch_mid = (ch["x0"] + ch["x1"]) / 2
            col = sum(1 for s in splits if ch_mid > s)
            buckets[col].append(ch["text"])
        if debug:
            table.append(["|".join(b).strip() for b in buckets])
        else:
            table.append(["".join(b).strip() for b in buckets])
    return table


def extract_page(page, y_tolerance, min_gap, min_coverage, debug=False):
    unique_chars = get_unique_chars(page)
    if not unique_chars:
        return None
    page_x0 = page.bbox[0]
    page_x1 = page.bbox[2]
    row_chars = group_chars_into_rows(unique_chars, y_tolerance)
    splits = find_column_splits(row_chars, page_x0, page_x1, min_gap, min_coverage)
    table = build_table(row_chars, splits, debug=debug)
    if not table:
        return None
    df = pd.DataFrame(table)
    df = df.replace("", pd.NA).dropna(axis=1, how="all").fillna("")
    df = df.replace("", pd.NA).dropna(axis=0, how="all").fillna("")
    return df


def _extract_dataframes(data):
    pages        = data.get("pages", [])
    crop         = data.get("crop", None)
    y_tolerance  = float(data.get("y_tolerance", 3))
    min_gap      = float(data.get("min_gap", 6))
    min_coverage = float(data.get("min_coverage", 0.3))
    debug        = data.get("debug", False)

    results = []
    with pdfplumber.open(PDF_PATH) as pdf:
        for page_num in pages:
            if page_num >= len(pdf.pages):
                continue
            page = pdf.pages[page_num]
            if crop:
                page = page.crop((crop["x0"], crop["y0"], crop["x1"], crop["y1"]))
            df = extract_page(page, y_tolerance, min_gap, min_coverage, debug=debug)
            if df is not None:
                results.append((f"Page{page_num + 1}", df))
    return results


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/config")
def config():
    """Initial app state — replaces Jinja template variables."""
    if PDF_PATH:
        count, pages_info = get_pdf_info()
    else:
        count, pages_info = 0, []
    return jsonify({
        "page_count": count,
        "pages_info": pages_info,
        "cli_mode":   CLI_MODE,
        "filename":   os.path.basename(PDF_PATH) if PDF_PATH else "",
    })


@app.route("/page/<int:page_num>")
def page_image(page_num):
    img_b64, w, h = get_pdf_page_image(page_num)
    return jsonify({"image": img_b64, "width": w, "height": h})


@app.route("/upload", methods=["POST"])
def upload_pdf():
    """Accept a PDF via multipart upload (drag-and-drop fallback)."""
    global PDF_PATH
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Please select a PDF file"}), 400
    tmp_dir = tempfile.mkdtemp()
    path = os.path.join(tmp_dir, f.filename)
    f.save(path)
    PDF_PATH = path
    count, pages_info = get_pdf_info()
    return jsonify({"ok": True, "page_count": count, "pages_info": pages_info,
                    "filename": f.filename})


@app.route("/open-file", methods=["POST"])
def open_file_path():
    """Receive a path chosen via Tauri native open dialog."""
    global PDF_PATH
    data = request.json
    path = data.get("path", "")
    if not path or not os.path.isfile(path):
        return jsonify({"error": "File non trovato"}), 400
    PDF_PATH = path
    count, pages_info = get_pdf_info()
    return jsonify({"ok": True, "page_count": count, "pages_info": pages_info,
                    "filename": os.path.basename(path)})


@app.route("/splits", methods=["POST"])
def get_splits():
    data         = request.json
    page_num     = data.get("page", 0)
    crop         = data.get("crop", None)
    y_tolerance  = float(data.get("y_tolerance", 3))
    min_gap      = float(data.get("min_gap", 6))
    min_coverage = float(data.get("min_coverage", 0.3))

    with pdfplumber.open(PDF_PATH) as pdf:
        if page_num >= len(pdf.pages):
            return jsonify({"error": "Page out of range"}), 400
        page = pdf.pages[page_num]
        if crop:
            page = page.crop((crop["x0"], crop["y0"], crop["x1"], crop["y1"]))
        unique_chars = get_unique_chars(page)
        if not unique_chars:
            return jsonify({"splits": [], "page_x0": page.bbox[0]})
        page_x0 = page.bbox[0]
        page_x1 = page.bbox[2]
        row_chars = group_chars_into_rows(unique_chars, y_tolerance)
        splits = find_column_splits(row_chars, page_x0, page_x1, min_gap, min_coverage)

    return jsonify({"splits": splits, "page_x0": page_x0})


def _write_temp_excel(results, filename):
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx", prefix=filename[:-5] + "_")
    with pd.ExcelWriter(tmp.name, engine="openpyxl") as writer:
        for sheet_name, df in results:
            df.to_excel(writer, sheet_name=sheet_name, index=False, header=False)
            ws = writer.sheets[sheet_name]
            for col in ws.columns:
                max_len = max((len(str(cell.value)) for cell in col if cell.value), default=0)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 60)
    return tmp.name


def _write_temp_csv(results, filename):
    all_dfs = [df for _, df in results]
    combined = pd.concat(all_dfs, ignore_index=True)
    csv_text = combined.to_csv(index=False, header=False, lineterminator='\n', sep=';')
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv", prefix=filename[:-4] + "_",
                                      mode="w", encoding="utf-8", newline='')
    tmp.write(csv_text)
    tmp.close()
    return tmp.name


@app.route("/extract", methods=["POST"])
def extract():
    data = request.json
    results = _extract_dataframes(data)
    if not results:
        return jsonify({"error": "No data found in selected region/pages"}), 400
    return jsonify({"ok": True, "tmp": _write_temp_excel(results, "extracted_tables.xlsx"),
                    "filename": "extracted_tables.xlsx"})


@app.route("/extract-csv", methods=["POST"])
def extract_csv():
    data = request.json
    results = _extract_dataframes(data)
    if not results:
        return jsonify({"error": "No data found in selected region/pages"}), 400
    return jsonify({"ok": True, "tmp": _write_temp_csv(results, "extracted_tables.csv"),
                    "filename": "extracted_tables.csv"})


@app.route("/extract-tsv", methods=["POST"])
def extract_tsv():
    data = request.json
    results = _extract_dataframes(data)
    if not results:
        return jsonify({"error": "No data found in selected region/pages"}), 400
    all_dfs = [df for _, df in results]
    combined = pd.concat(all_dfs, ignore_index=True)
    tsv = combined.to_csv(index=False, header=False, lineterminator='\r\n', sep='\t')
    return jsonify({"ok": True, "tsv": tsv})


@app.route("/debug-extract", methods=["POST"])
def debug_extract():
    data = request.json
    data["debug"] = True
    results = _extract_dataframes(data)
    if not results:
        return jsonify({"error": "No data found in selected region/pages"}), 400
    return jsonify({"ok": True, "tmp": _write_temp_excel(results, "debug_splits.xlsx"),
                    "filename": "debug_splits.xlsx"})


@app.route("/confirm", methods=["POST"])
def confirm():
    """CLI mode: extract, write CSV to real stdout, then exit."""
    data = request.json
    results = _extract_dataframes(data)
    if not results:
        return jsonify({"error": "No data found in selected region/pages"}), 400

    combined = pd.concat([df for _, df in results], ignore_index=True)
    sys.__stdout__.write(combined.to_csv(index=False, header=False, lineterminator='\n'))
    sys.__stdout__.flush()

    import threading, time
    threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start()
    return jsonify({"ok": True})


if __name__ == "__main__":
    if "--pdf" in sys.argv:
        PDF_PATH = sys.argv[sys.argv.index("--pdf") + 1]
    app.run(debug=False, port=5050)
