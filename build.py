"""
Build script for PDFTableExtractor.
Usage:
    python build.py           # full build: PyInstaller backend + Tauri shell
    python build.py --backend # rebuild PyInstaller backend only
    python build.py --tauri   # rebuild Tauri shell only
"""

import os
import shutil
import subprocess
import sys
import time

BASE  = os.path.dirname(os.path.abspath(__file__))
DIST  = os.path.join(BASE, "dist")
SHELL = os.path.join(BASE, "src", "shell")


# ── Guards ────────────────────────────────────────────────────────────────────

def check_not_locked():
    """Abort early if the dist folder is locked by a running instance."""
    for candidate in ["PDFTableExtractor.exe", os.path.join("backend", "PDFTableExtractor.exe")]:
        exe = os.path.join(DIST, candidate)
        if not os.path.exists(exe):
            continue
        try:
            os.rename(exe, exe)
        except PermissionError:
            print("ERRORE: PDFTableExtractor.exe è ancora in esecuzione.")
            print("Chiudi l'applicazione e riprova.")
            sys.exit(1)


# ── Clean ─────────────────────────────────────────────────────────────────────

def _remove_readonly(func, path, _):
    """Error handler for shutil.rmtree: clear read-only flag and retry."""
    import stat
    os.chmod(path, stat.S_IWRITE)
    func(path)


def clean():
    for folder in ("build", "dist"):
        path = os.path.join(BASE, folder)
        if not os.path.exists(path):
            continue
        print(f"Removing {folder}/", end="", flush=True)
        for _ in range(10):
            try:
                shutil.rmtree(path, onexc=_remove_readonly)
                print()
                break
            except PermissionError:
                print(".", end="", flush=True)
                time.sleep(1)
        else:
            print(f"\nERRORE: impossibile eliminare {folder}/ dopo 10 tentativi.")
            print("Probabilmente Windows Defender sta scansionando i file.")
            print("Aggiungi la cartella del progetto alle esclusioni di Windows Defender e riprova.")
            sys.exit(1)


# ── PyInstaller backend ───────────────────────────────────────────────────────

def build_backend():
    print("\n-- Building Python backend (PyInstaller) --")
    spec  = os.path.join(BASE, "src", "processing", "build.spec")
    # Build into a temporary location; we'll move it into the final layout
    tmp   = os.path.join(BASE, "_backend_tmp")
    result = subprocess.run(
        [sys.executable, "-m", "PyInstaller", spec,
         f"--distpath={tmp}", "--noconfirm"],
        cwd=BASE,
    )
    if result.returncode != 0:
        print("\nBackend build failed.")
        sys.exit(result.returncode)

    # Remove PyInstaller intermediate artifacts
    build_dir = os.path.join(BASE, "build")
    if os.path.exists(build_dir):
        shutil.rmtree(build_dir)

    return os.path.join(tmp, "PDFTableExtractor")


# ── Tauri shell ───────────────────────────────────────────────────────────────

def build_tauri():
    print("\n-- Building Tauri shell --")
    result = subprocess.run(
        ["npm", "run", "build"],
        cwd=SHELL,
        shell=True,
    )
    if result.returncode != 0:
        print("\nTauri build failed.")
        sys.exit(result.returncode)

    tauri_exe = os.path.join(
        SHELL, "src-tauri", "target", "release", "pdf-table-extractor.exe"
    )
    if not os.path.exists(tauri_exe):
        print("Tauri exe not found after build.")
        sys.exit(1)

    return tauri_exe


# ── Assemble final dist ───────────────────────────────────────────────────────

def assemble(backend_dir, tauri_exe):
    """
    Final layout:
        dist/
          PDFTableExtractor.exe   ← Tauri shell (renamed)
          LEGGIMI.md
          backend/
            PDFTableExtractor.exe ← PyInstaller bundle
            _internal/
    """
    print("\n-- Assembling dist/ --")
    os.makedirs(DIST, exist_ok=True)

    # Tauri shell → dist/PDFTableExtractor.exe
    shutil.copy(tauri_exe, os.path.join(DIST, "PDFTableExtractor.exe"))

    # PyInstaller bundle → dist/backend/
    backend_dst = os.path.join(DIST, "backend")
    if os.path.exists(backend_dst):
        shutil.rmtree(backend_dst)
    shutil.copytree(backend_dir, backend_dst)

    # Docs
    docs_src = os.path.join(BASE, "LEGGIMI.md")
    if os.path.exists(docs_src):
        shutil.copy(docs_src, os.path.join(DIST, "LEGGIMI.md"))

    # Clean up temp backend build
    tmp = os.path.join(BASE, "_backend_tmp")
    if os.path.exists(tmp):
        shutil.rmtree(tmp)

    print(f"\nDone. Output: dist/PDFTableExtractor.exe")
    print(       f"             dist/backend/PDFTableExtractor.exe")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    only_backend = "--backend" in sys.argv
    only_tauri   = "--tauri"   in sys.argv

    check_not_locked()

    if only_backend:
        backend_dir = build_backend()
        dst = os.path.join(DIST, "backend")
        if os.path.exists(dst):
            shutil.rmtree(dst, onexc=_remove_readonly)
        os.makedirs(DIST, exist_ok=True)
        shutil.copytree(backend_dir, dst)
        shutil.rmtree(os.path.join(BASE, "_backend_tmp"), onexc=_remove_readonly)
        print("\nDone. Backend rebuilt in dist/backend/")

    elif only_tauri:
        tauri_exe = build_tauri()
        os.makedirs(DIST, exist_ok=True)
        shutil.copy(tauri_exe, os.path.join(DIST, "PDFTableExtractor.exe"))
        print("\nDone. Tauri shell rebuilt in dist/PDFTableExtractor.exe")

    else:
        clean()
        backend_dir = build_backend()
        tauri_exe   = build_tauri()
        assemble(backend_dir, tauri_exe)
