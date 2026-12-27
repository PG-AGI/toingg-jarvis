"""Include just the target's FLAC encoder. The wheel's flac-mac is Intel-only."""
import shutil
import sys
from pathlib import Path

from PyInstaller.config import CONF
from PyInstaller.utils.hooks import collect_data_files, get_module_file_attribute

datas = collect_data_files("speech_recognition", excludes=["flac-*"])
if sys.platform == "darwin":
    flac = shutil.which("flac")
    if not flac:
        raise RuntimeError("Install native FLAC with 'brew install flac'")
    codec = Path(CONF["workpath"]) / "flac-mac"
    shutil.copy2(flac, codec)
else:
    package = Path(get_module_file_attribute("speech_recognition")).parent
    codec = package / ("flac-win32.exe" if sys.platform == "win32" else "flac-linux-x86_64")
binaries = [(str(codec), "speech_recognition")]
