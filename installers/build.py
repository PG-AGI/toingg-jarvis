"""Run from a clean Python 3.12 environment on the target platform."""
import argparse
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"


def parse_version(value):
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", value, re.ASCII):
        raise argparse.ArgumentTypeError("Expected a numeric version such as 1.2.3 or v1.2.3")
    return value.removeprefix("v")


def check(executable):
    # A fresh cwd catches accidental dependencies on the source checkout.
    with tempfile.TemporaryDirectory(prefix="Jarvis smoke test ") as cwd:
        subprocess.run([executable, "--self-test"], cwd=cwd, check=True, timeout=90)


def windows(version):
    compiler = os.environ.get("ISCC") or shutil.which("ISCC.exe")
    if not compiler:
        for variable, suffix in (("ProgramFiles(x86)", ""), ("LOCALAPPDATA", "Programs")):
            if variable in os.environ:
                candidate = Path(os.environ[variable]) / suffix / "Inno Setup 6" / "ISCC.exe"
                if candidate.exists():
                    compiler = candidate
                    break
    if not compiler:
        raise RuntimeError("Install Inno Setup 6 or set ISCC to the path of ISCC.exe")
    subprocess.run([compiler, "/Qp", HERE / "Jarvis.iss"], check=True)
    return DIST / f"Jarvis-{version}-windows-x64.exe"


def macos(version):
    app = DIST / "Jarvis.app"
    archive = DIST / f"Jarvis-{version}-macos-{platform.machine()}.zip"
    subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app, archive], check=True)
    with tempfile.TemporaryDirectory(prefix="Extracted Jarvis ") as temp:
        subprocess.run(["ditto", "-x", "-k", archive, temp], check=True)
        installed = Path(temp) / app.name
        subprocess.run(["codesign", "--verify", "--deep", "--strict", installed], check=True)
        check(installed / "Contents/MacOS/Jarvis")
    return archive


def debian(version):
    archive = DIST / f"toingg-jarvis_{version}_amd64.deb"
    with tempfile.TemporaryDirectory(prefix="Packaged Jarvis ") as temp:
        root = Path(temp) / "pkg"
        binary = Path("opt/toingg-jarvis/Jarvis")
        shutil.copytree(DIST / "Jarvis", root / binary.parent, symlinks=True)
        control = root / "DEBIAN/control"
        control.parent.mkdir()
        control.write_text(
            "Package: toingg-jarvis\n"
            f"Version: {version}\n"
            "Architecture: amd64\n"
            "Section: utils\n"
            "Priority: optional\n"
            "Maintainer: PG-AGI <PG-AGI@users.noreply.github.com>\n"
            "Depends: libc6 (>= 2.35), libportaudio2, libstdc++6\n"
            "Description: Toingg Jarvis voice assistant\n",
            encoding="utf-8",
        )
        desktop = root / "usr/share/applications/toingg-jarvis.desktop"
        desktop.parent.mkdir(parents=True)
        desktop.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Toingg Jarvis\n"
            f"Exec=/{binary}\n"
            "Terminal=true\n"
            "Categories=Utility;\n",
            encoding="utf-8",
        )
        subprocess.run(["dpkg-deb", "--root-owner-group", "--build", root, archive], check=True)
        extracted = Path(temp) / "extracted"
        subprocess.run(["dpkg-deb", "--extract", archive, extracted], check=True)
        check(extracted / binary)
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", type=parse_version)
    parser.add_argument("--freeze-only", action="store_true", help="Stop after testing the native executable")
    args = parser.parse_args()
    if sys.platform not in ("win32", "linux", "darwin"):
        parser.error("Supported targets are Windows, Linux and macOS")
    if sys.platform != "darwin" and platform.machine().lower() not in ("amd64", "x86_64"):
        parser.error("Windows and Linux builds require x64")
    os.environ["JARVIS_VERSION"] = args.version
    os.environ.setdefault("PYINSTALLER_CONFIG_DIR", str(ROOT / "build/pyinstaller-cache"))
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
        "--log-level", "WARN", HERE / "Jarvis.spec",
    ], cwd=ROOT, check=True)
    check(DIST / "Jarvis" / ("Jarvis.exe" if sys.platform == "win32" else "Jarvis"))
    if args.freeze_only:
        return
    package = {"win32": windows, "linux": debian, "darwin": macos}[sys.platform](args.version)
    if not package.is_file():
        raise RuntimeError(f"Missing package {package}")
    print(f"Built {package.name} ({package.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
