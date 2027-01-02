# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置 —— 素纸（SuZhi）V1.01（onefile / windowed）。

要点：
  * engine/*.py 以显式源码 datas + hiddenimports 随包（避免把 engine/__pycache__ 打进包）。
  * ui/ 与 data/ad_word_db.json 一并进包；data 里那份只是**首次运行兜底**，
    实际持久化路径是 exe 同目录的 data/ad_word_db.json。
  * jieba 需要 hiddenimports + collect_data_files，否则 dict.txt 缺失会导致
    词典为空、中词注入判据失效。
"""

import glob
import os

from PyInstaller.utils.hooks import collect_data_files

# SPECPATH 由 PyInstaller 注入 = 本 spec 所在目录（即项目根）
project_root = globals().get('SPECPATH') or os.path.abspath('.')  # noqa: F821
engine_dir = os.path.join(project_root, 'engine')

datas = [
    (os.path.join(project_root, 'ui'), 'ui'),
    (os.path.join(project_root, 'data', 'ad_word_db.json'), 'data'),
]
# 仅打包 engine/*.py，排除 __pycache__/*.pyc 避免体积膨胀
datas += [(p, 'engine') for p in sorted(glob.glob(os.path.join(engine_dir, '*.py')))]
datas += collect_data_files('jieba')

# engine/*.py 必须在**分析期**可见：cleaner_v4 依赖 difflib / unicodedata 等标准库，
# 只把源码塞进 datas 而不让 PyInstaller 分析，运行时会 ModuleNotFoundError。
# 因此 pathex 带上 engine，hiddenimports 显式点名四个模块（datas 里的副本作为兜底）。
hiddenimports = [
    'jieba',
    'chapter_parser',
    'common_words',
    'ad_word_db',
    'cleaner_v4',
]

a = Analysis(  # noqa: F821
    ['app.py'],
    pathex=[project_root, engine_dir],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'pandas',
        'PIL',
        'PyQt5',
        'PySide2',
        'PySide6',
        'scipy',
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='SuZhi_V1.01',
    icon=os.path.join(project_root, 'assets', 'logo.ico'),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
