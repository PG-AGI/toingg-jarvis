# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from pathlib import Path

here = Path(SPECPATH)
root = here.parent
data = [(str(root / name), ".") for name in (
    "jarvis_web.html", "jarvis_visual.html", "config.example.json", "LICENSE"
)]
if sys.platform == "darwin":
    data.append((str(here / "Start.command"), "."))

analysis = Analysis(
    [str(here / "entry.py")], pathex=[str(root)], datas=data,
    hookspath=[str(here / "hooks")],
)
archive = PYZ(analysis.pure)
exe = EXE(
    archive, analysis.scripts, [], exclude_binaries=True, name="Jarvis",
    console=True, upx=False, codesign_identity=os.environ.get("MAC_SIGN_IDENTITY") or None,
)
files = COLLECT(exe, analysis.binaries, analysis.datas, name="Jarvis", upx=False)
if sys.platform == "darwin":
    app = BUNDLE(
        files, name="Jarvis.app", bundle_identifier="com.toingg.jarvis",
        version=os.environ["JARVIS_VERSION"],
        info_plist={
            "CFBundleVersion": os.environ["JARVIS_VERSION"],
            "LSBackgroundOnly": False,
            "NSMicrophoneUsageDescription": "Jarvis listens for wake words and voice commands.",
        },
    )
