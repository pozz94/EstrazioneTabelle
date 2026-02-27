"""
PDF Table Extractor — standalone launcher.

Usage:
    python main.py                      # GUI mode (pywebview), open a file from the UI
    python main.py file.pdf             # GUI mode with file pre-loaded
    python main.py --stdout file.pdf    # CLI mode: "Confirm" prints CSV to stdout

When launched by the Tauri shell (FLASK_PORT env var is set):
    - Runs Flask only, no pywebview window (Tauri manages the window)
    - Port is taken from FLASK_PORT instead of auto-detected

When built with PyInstaller:
    PDFTableExtractor.exe [--stdout] [file.pdf]
"""

import sys
import os
import threading
import socket
import time
import urllib.request
import traceback


def find_free_port(start=5050):
    for port in range(start, start + 100):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


LOADING_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="UTF-8">
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    background: #0f0f11;
    display: flex; align-items: center; justify-content: center;
    height: 100vh;
    font-family: 'Segoe UI', sans-serif;
    color: #6b6b80;
    flex-direction: column;
    gap: 20px;
  }
  .title { color: #e8ff47; font-size: 18px; font-weight: 800; letter-spacing: -0.5px; }
  .dot { display: inline-block; animation: blink 1.2s infinite; }
  .dot:nth-child(2) { animation-delay: 0.2s; }
  .dot:nth-child(3) { animation-delay: 0.4s; }
  @keyframes blink { 0%,80%,100%{opacity:0} 40%{opacity:1} }
</style>
</head>
<body>
  <div class="title">ESTRATTORE TABELLE PDF</div>
  <div>
    Avvio in corso
    <span class="dot">.</span><span class="dot">.</span><span class="dot">.</span>
  </div>
</body>
</html>"""


def wait_and_redirect(window, port, timeout=10):
    """Wait for Flask in a background thread then redirect the window."""
    start = time.time()
    while time.time() - start < timeout:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/config")
            window.load_url(f"http://127.0.0.1:{port}/app.html")
            return
        except Exception:
            time.sleep(0.05)
    window.load_html("<body style='background:#0f0f11;color:#ff5e5e;font-family:monospace;"
                     "display:flex;align-items:center;justify-content:center;height:100vh'>"
                     "Errore: il backend non si è avviato.</body>")


def hide_console():
    """Hide the console window on Windows (GUI-only mode)."""
    try:
        import ctypes
        ctypes.windll.user32.ShowWindow(
            ctypes.windll.kernel32.GetConsoleWindow(), 0
        )
    except Exception:
        pass


def run_flask_only(port, pdf_path, cli_mode):
    """Run Flask and block — used when Tauri is managing the window."""
    import logging
    import app as app_module
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.ERROR)
    if pdf_path:
        app_module.PDF_PATH = pdf_path
    if cli_mode:
        app_module.CLI_MODE = True
    app_module.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


def main():
    try:
        cli_mode = "--stdout" in sys.argv

        pdf_path = None
        for arg in sys.argv[1:]:
            if arg == "--stdout":
                continue
            if not arg.startswith("-") and arg.lower().endswith(".pdf"):
                pdf_path = os.path.abspath(arg)
                break

        # If launched by Tauri, FLASK_PORT is set — run as headless backend only
        tauri_port = os.environ.get("FLASK_PORT")
        if tauri_port:
            port = int(tauri_port)
            run_flask_only(port, pdf_path, cli_mode)
            return

        # Standalone mode — manage own window via pywebview
        if not cli_mode:
            hide_console()

        port = find_free_port()
        flask_error = []

        def start_flask():
            try:
                import logging
                import app as app_module
                log = logging.getLogger("werkzeug")
                log.setLevel(logging.ERROR)
                if pdf_path:
                    app_module.PDF_PATH = pdf_path
                if cli_mode:
                    app_module.CLI_MODE = True
                app_module.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
            except Exception as e:
                flask_error.append(str(e))
                traceback.print_exc()

        t = threading.Thread(target=start_flask, daemon=True)
        t.start()

        import webview

        window = webview.create_window(
            "PDF Table Extractor",
            html=LOADING_HTML,
            width=1400,
            height=900,
            min_size=(1000, 700),
        )

        redirect_thread = threading.Thread(
            target=wait_and_redirect, args=(window, port), daemon=True
        )
        redirect_thread.start()

        webview.start()

    except Exception:
        traceback.print_exc()
        input("Press Enter to exit...")


if __name__ == "__main__":
    main()
