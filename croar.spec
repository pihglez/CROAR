# -*- mode: python ; coding: utf-8 -*-
# from PyInstaller.utils.hooks import collect_submodules
# from PyInstaller.utils.hooks import collect_all
# hidden_imports = collect_submodules('pypdf')
# pyside6_datas, pyside6_binaries, pyside6_hiddenimports = (
#     collect_all('PySide6')
# )

from PyInstaller.utils.hooks import copy_metadata

a = Analysis(
    ['croar.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        *copy_metadata('pypdf'),
    ],
    hiddenimports=[
        'pypdf',
    ],
##    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="CROAR",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon='croar.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
