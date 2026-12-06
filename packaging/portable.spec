# PyInstaller spec for portable DEVFACTORY
import sys
from pathlib import Path

block_cipher = None

# Project root
project_root = Path(r'E:\new projects\innodata')

# Data files to include
datas = [
    (str(project_root / 'backend' / 'devfactory'), 'devfactory'),
    (str(project_root / 'prompts'), 'prompts'),
    (str(project_root / 'golden'), 'golden'),
    (str(project_root / 'frontend' / 'dist'), 'frontend/dist'),
]

a = Analysis(
    ['launcher_portable.py'],
    pathex=[str(Path(r'E:\new projects\innodata\packaging'))],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'uvicorn.loops.auto',
        'uvicorn.loops.asyncio',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.http.h11_impl',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan.on',
        'uvicorn.lifespan.off',
        'anthropic',
        'pydantic',
        'pydantic_settings',
        'fastapi',
        'starlette',
        'httpx',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='DEVFACTORY',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    onedir=True,
)
