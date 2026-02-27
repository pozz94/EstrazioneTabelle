# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for PDF Table Extractor
#
# Build with:   pyinstaller build.spec
# Output:       dist/PDFTableExtractor/PDFTableExtractor.exe

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

hiddenimports = (
    collect_submodules('fitz') +
    collect_submodules('pymupdf') +
    collect_submodules('pdfplumber') +
    collect_submodules('pdfminer') +
    collect_submodules('charset_normalizer') +
    collect_submodules('flask_cors')
)

datas = (
    collect_data_files('pymupdf') +
    collect_data_files('pdfplumber') +
    collect_data_files('pdfminer')
)

import os as _os
_here = SPECPATH  # absolute path to the directory containing this spec file

a = Analysis(
    [_os.path.join(_here, 'main.py')],
    pathex=[_here],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'scipy', 'numpy.tests'],
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PDFTableExtractor',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    # console=True is required so that CLI mode can write CSV to stdout
    console=True,
    # icon='icon.ico',  # uncomment and provide an .ico file for a custom icon
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PDFTableExtractor',
)
