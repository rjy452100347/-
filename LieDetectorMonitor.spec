# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all
from pathlib import PurePath
import os

standalone = os.environ.get('MONITOR_ONEFILE') == '1'

datas = [('assets', 'assets')]
if standalone:
    datas += [('dist/LieDetectorMonitor/licenses', 'licenses'),
              ('THIRD_PARTY_NOTICES.md', '.'), ('README.md', '.')]
binaries = []
hiddenimports = []
tmp_ret = collect_all('windows_capture')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
# Qt uses Windows' unversioned ICU API. Conda's ICU DLL has version-suffixed
# exports and must not shadow the operating-system library in a frozen app.
a.binaries = [entry for entry in a.binaries
              if PurePath(entry[0]).name.lower() not in {'icuuc.dll', 'icuin.dll', 'icudt.dll'}]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries if standalone else [],
    a.datas if standalone else [],
    exclude_binaries=not standalone,
    name='LieDetectorMonitor-standalone' if standalone else 'LieDetectorMonitor',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
if not standalone:
    coll = COLLECT(
        exe, a.binaries, a.datas,
        strip=False, upx=True, upx_exclude=[], name='LieDetectorMonitor',
    )
