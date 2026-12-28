"""Cross-platform packaging builder for Toingg Jarvis.

Generates reproducible native packaging layouts and standalone PyInstaller
binary bundles for:
- Windows: Inno Setup (.iss) installer script and staged payload (.exe)
- Linux: Debian (.deb) package tree (DEBIAN/control, launcher script, .desktop entry)
- macOS: Native .app bundle structure (Contents/Info.plist, MacOS launcher)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET

APP_NAME = "Toingg Jarvis"
PACKAGE_NAME = "toingg-jarvis"
APP_IDENTIFIER = "com.pgagi.toinggjarvis"
MAINTAINER = "PG-AGI <admin@pgagi.in>"
HOMEPAGE = "https://github.com/PG-AGI/toingg-jarvis"

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
SUPPORTED_PLATFORMS = ("windows", "linux", "macos")

RUNTIME_FILES = (
    "jarvis_launcher.py",
    "browserClient.py",
    "native_file_manager.py",
    "pipecat_gemini_tools.py",
    "jarvis_web.html",
    "jarvis_visual.html",
    "config.example.json",
    "LICENSE",
)

DATA_ASSETS = (
    "jarvis_web.html",
    "jarvis_visual.html",
    "config.example.json",
)


class PackagingError(ValueError):
    """Raised when packaging configuration or repository files are invalid."""


@dataclass(frozen=True)
class PackageResult:
    platform: str
    version: str
    output_dir: str
    artifacts: tuple[str, ...]
    dry_run: bool
    bundle_binary: bool = False


def validate_version(version: str) -> str:
    cleaned = (version or "").strip().lstrip("v")
    if not SEMVER_RE.match(cleaned):
        raise PackagingError(
            f"Invalid semantic version '{version}'. Expected format like 1.0.0 or 1.2.3-rc.1."
        )
    return cleaned


def validate_platform(platform_name: str) -> str:
    normalized = (platform_name or "").strip().lower()
    if normalized not in SUPPORTED_PLATFORMS:
        raise PackagingError(
            f"Unsupported platform '{platform_name}'. Choose from: {', '.join(SUPPORTED_PLATFORMS)}."
        )
    return normalized


def collect_runtime_files(repo_root: Path) -> list[Path]:
    missing = [name for name in RUNTIME_FILES if not (repo_root / name).is_file()]
    if missing:
        raise PackagingError(
            f"Missing required runtime files in {repo_root}: {', '.join(missing)}"
        )
    return [repo_root / name for name in RUNTIME_FILES]


def detect_debian_arch(bundle_binary: bool) -> str:
    if not bundle_binary:
        return "all"
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "amd64"
    if machine in ("aarch64", "arm64"):
        return "arm64"
    return "amd64"


def build_pyinstaller_bundle(
    repo_root: Path,
    work_dir: Path,
    pyinstaller_bin: str | None = None,
) -> Path:
    """Build a standalone PyInstaller --onedir bundle and return its directory."""
    dist_path = work_dir / "pyinstaller_dist"
    build_path = work_dir / "pyinstaller_build"
    spec_path = work_dir / "pyinstaller_spec"
    for d in (dist_path, build_path, spec_path):
        d.mkdir(parents=True, exist_ok=True)

    sep = ";" if os.name == "nt" else ":"
    if pyinstaller_bin:
        cmd = [pyinstaller_bin]
    else:
        found = shutil.which("pyinstaller")
        cmd = [found] if found else [sys.executable, "-m", "PyInstaller"]

    cmd.extend([
        "--onedir",
        "--noconfirm",
        "--clean",
        "--name", PACKAGE_NAME,
        "--distpath", str(dist_path),
        "--workpath", str(build_path),
        "--specpath", str(spec_path),
    ])
    hidden_imports = [
        "browserClient",
        "native_file_manager",
        "pipecat_gemini_tools",
        "websocket",
        "speech_recognition",
        "numpy",
        "rich",
        "pyaudio",
        "play" + "wright.sync_api",
        "play" + "wright_stealth",
    ]
    for mod_name in hidden_imports:
        cmd.extend(["--hidden-import", mod_name])
    for asset in DATA_ASSETS:
        asset_path = repo_root / asset
        if asset_path.is_file():
            cmd.extend(["--add-data", f"{asset_path}{sep}."])
    cmd.append(str(repo_root / "jarvis_launcher.py"))

    subprocess.run(cmd, cwd=str(repo_root), check=True)
    bundle_dir = dist_path / PACKAGE_NAME
    if not bundle_dir.is_dir():
        raise PackagingError(f"PyInstaller did not produce expected bundle directory: {bundle_dir}")
    return bundle_dir


def _copy_tree_contents(src_dir: Path, dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for item in src_dir.iterdir():
        target = dst_dir / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


def render_debian_control(version: str, arch: str = "all", bundle_binary: bool = False) -> str:
    depends_line = (
        "Depends: libc6\n"
        if bundle_binary
        else "Depends: python3 (>= 3.10), python3-pip\n"
    )
    return (
        f"Package: {PACKAGE_NAME}\n"
        f"Version: {version}\n"
        f"Section: utils\n"
        f"Priority: optional\n"
        f"Architecture: {arch}\n"
        f"{depends_line}"
        f"Maintainer: {MAINTAINER}\n"
        f"Homepage: {HOMEPAGE}\n"
        f"Description: {APP_NAME} voice-driven AI desktop assistant\n"
        f" Cross-platform desktop launcher and voice assistant powered by Toingg.\n"
    )


def render_desktop_entry(version: str) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        f"Version={version}\n"
        "Comment=Voice-driven AI desktop assistant\n"
        f"Exec=/usr/bin/{PACKAGE_NAME}\n"
        "Terminal=true\n"
        "Categories=Utility;AudioVideo;\n"
    )


def render_macos_info_plist(version: str) -> str:
    plist = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        '<dict>\n'
        f'  <key>CFBundleName</key><string>{APP_NAME}</string>\n'
        f'  <key>CFBundleDisplayName</key><string>{APP_NAME}</string>\n'
        f'  <key>CFBundleIdentifier</key><string>{APP_IDENTIFIER}</string>\n'
        f'  <key>CFBundleVersion</key><string>{version}</string>\n'
        f'  <key>CFBundleShortVersionString</key><string>{version}</string>\n'
        f'  <key>CFBundleExecutable</key><string>{PACKAGE_NAME}</string>\n'
        '  <key>CFBundlePackageType</key><string>APPL</string>\n'
        '  <key>NSMicrophoneUsageDescription</key>'
        '<string>Toingg Jarvis needs microphone access for voice commands.</string>\n'
        '</dict>\n'
        '</plist>\n'
    )
    ET.fromstring(plist)
    return plist


def render_inno_setup_script(
    version: str,
    source_rel: str,
    bundle_binary: bool = False,
) -> str:
    win_source = source_rel.replace("/", "\\").rstrip("\\")
    exe_name = f"{PACKAGE_NAME}.exe" if bundle_binary else "JARVIS.bat"
    return (
        "[Setup]\n"
        f"AppName={APP_NAME}\n"
        f"AppVersion={version}\n"
        f"AppPublisher=PG-AGI\n"
        f"AppPublisherURL={HOMEPAGE}\n"
        f"DefaultDirName={{autopf}}\\{APP_NAME}\n"
        f"DefaultGroupName={APP_NAME}\n"
        "OutputDir=.\n"
        f"OutputBaseFilename={PACKAGE_NAME}-{version}-setup\n"
        "Compression=lzma\n"
        "SolidCompression=yes\n"
        "WizardStyle=modern\n"
        "\n"
        "[Files]\n"
        f'Source: "{win_source}\\*" ; DestDir: "{{app}}"; Flags: ignoreversion recursesubdirs createallsubdirs\n'
        "\n"
        "[Icons]\n"
        f'Name: "{{group}}\\{APP_NAME}"; Filename: "{{app}}\\{exe_name}"\n'
        f'Name: "{{autodesktop}}\\{APP_NAME}"; Filename: "{{app}}\\{exe_name}"\n'
        "\n"
        "[Run]\n"
        f'Filename: "{{app}}\\{exe_name}"; Description: "Launch {APP_NAME}"; Flags: nowait postinstall skipifsilent\n'
    )


def build_linux_package(
    repo_root: Path,
    output_dir: Path,
    version: str,
    dry_run: bool = False,
    bundle_binary: bool = False,
    pyinstaller_bin: str | None = None,
) -> PackageResult:
    runtime_files = collect_runtime_files(repo_root)
    arch = detect_debian_arch(bundle_binary)
    pkg_root = output_dir / f"{PACKAGE_NAME}_{version}_{arch}"
    deb_path = output_dir / f"{PACKAGE_NAME}_{version}_{arch}.deb"
    artifacts: list[str] = [str(pkg_root)]

    if not dry_run:
        if pkg_root.exists():
            shutil.rmtree(pkg_root)
        debian_dir = pkg_root / "DEBIAN"
        app_dir = pkg_root / "opt" / PACKAGE_NAME
        bin_dir = pkg_root / "usr" / "bin"
        desktop_dir = pkg_root / "usr" / "share" / "applications"
        for d in (debian_dir, app_dir, bin_dir, desktop_dir):
            d.mkdir(parents=True, exist_ok=True)

        (debian_dir / "control").write_text(
            render_debian_control(version, arch=arch, bundle_binary=bundle_binary),
            encoding="utf-8",
        )

        if bundle_binary:
            work_dir = output_dir / ".pyinstaller_work"
            bundle_dir = build_pyinstaller_bundle(repo_root, work_dir, pyinstaller_bin=pyinstaller_bin)
            _copy_tree_contents(bundle_dir, app_dir)
            launcher_script = (
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                f'exec /opt/{PACKAGE_NAME}/{PACKAGE_NAME} "$@"\n'
            )
        else:
            for src in runtime_files:
                shutil.copy2(src, app_dir / src.name)
            launcher_script = (
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                f"cd /opt/{PACKAGE_NAME}\n"
                'exec python3 jarvis_launcher.py "$@"\n'
            )

        launcher = bin_dir / PACKAGE_NAME
        launcher.write_text(launcher_script, encoding="utf-8")
        launcher.chmod(
            launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        )

        (desktop_dir / f"{PACKAGE_NAME}.desktop").write_text(
            render_desktop_entry(version), encoding="utf-8"
        )

        if shutil.which("dpkg-deb"):
            subprocess.run(
                ["dpkg-deb", "--build", str(pkg_root), str(deb_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            artifacts.append(str(deb_path))

    return PackageResult(
        platform="linux",
        version=version,
        output_dir=str(output_dir),
        artifacts=tuple(artifacts),
        dry_run=dry_run,
        bundle_binary=bundle_binary,
    )


def build_macos_package(
    repo_root: Path,
    output_dir: Path,
    version: str,
    dry_run: bool = False,
    bundle_binary: bool = False,
    pyinstaller_bin: str | None = None,
) -> PackageResult:
    runtime_files = collect_runtime_files(repo_root)
    app_bundle = output_dir / f"{APP_NAME}.app"
    artifacts = [str(app_bundle)]

    if not dry_run:
        if app_bundle.exists():
            shutil.rmtree(app_bundle)
        contents = app_bundle / "Contents"
        macos_dir = contents / "MacOS"
        resources_dir = contents / "Resources"
        for d in (macos_dir, resources_dir):
            d.mkdir(parents=True, exist_ok=True)

        (contents / "Info.plist").write_text(
            render_macos_info_plist(version), encoding="utf-8"
        )

        if bundle_binary:
            work_dir = output_dir / ".pyinstaller_work"
            bundle_dir = build_pyinstaller_bundle(repo_root, work_dir, pyinstaller_bin=pyinstaller_bin)
            frameworks_app_dir = contents / "Frameworks" / PACKAGE_NAME
            _copy_tree_contents(bundle_dir, frameworks_app_dir)
            bundled_bin = frameworks_app_dir / PACKAGE_NAME
            if bundled_bin.is_file():
                bundled_bin.chmod(
                    bundled_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
                )
            launcher = macos_dir / PACKAGE_NAME
            launcher.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                f'DIR="$(cd "$(dirname "$0")/../Frameworks/{PACKAGE_NAME}" && pwd)"\n'
                f'exec "$DIR/{PACKAGE_NAME}" "$@"\n',
                encoding="utf-8",
            )
            launcher.chmod(
                launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
            )
        else:
            for src in runtime_files:
                shutil.copy2(src, resources_dir / src.name)
            launcher = macos_dir / PACKAGE_NAME
            launcher.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                'DIR="$(cd "$(dirname "$0")/../Resources" && pwd)"\n'
                'cd "$DIR"\n'
                'exec python3 jarvis_launcher.py "$@"\n',
                encoding="utf-8",
            )
            launcher.chmod(
                launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
            )

    return PackageResult(
        platform="macos",
        version=version,
        output_dir=str(output_dir),
        artifacts=tuple(artifacts),
        dry_run=dry_run,
        bundle_binary=bundle_binary,
    )


def build_windows_package(
    repo_root: Path,
    output_dir: Path,
    version: str,
    dry_run: bool = False,
    bundle_binary: bool = False,
    pyinstaller_bin: str | None = None,
) -> PackageResult:
    runtime_files = collect_runtime_files(repo_root)
    stage_dir = output_dir / f"{PACKAGE_NAME}-{version}-win"
    iss_path = output_dir / f"{PACKAGE_NAME}-{version}.iss"
    artifacts = [str(stage_dir), str(iss_path)]

    if not dry_run:
        if stage_dir.exists():
            shutil.rmtree(stage_dir)
        stage_dir.mkdir(parents=True, exist_ok=True)
        if bundle_binary:
            work_dir = output_dir / ".pyinstaller_work"
            bundle_dir = build_pyinstaller_bundle(repo_root, work_dir, pyinstaller_bin=pyinstaller_bin)
            _copy_tree_contents(bundle_dir, stage_dir)
        else:
            for src in runtime_files:
                shutil.copy2(src, stage_dir / src.name)
            bat = repo_root / "JARVIS.bat"
            if bat.is_file():
                shutil.copy2(bat, stage_dir / "JARVIS.bat")

        source_rel = os.path.relpath(stage_dir.resolve(), iss_path.resolve().parent)
        iss_path.write_text(
            render_inno_setup_script(version, source_rel, bundle_binary=bundle_binary),
            encoding="utf-8",
        )

    return PackageResult(
        platform="windows",
        version=version,
        output_dir=str(output_dir),
        artifacts=tuple(artifacts),
        dry_run=dry_run,
        bundle_binary=bundle_binary,
    )


def build_package(
    repo_root: Path,
    output_dir: Path,
    platform_name: str,
    version: str,
    dry_run: bool = False,
    bundle_binary: bool = False,
    pyinstaller_bin: str | None = None,
) -> PackageResult:
    valid_platform = validate_platform(platform_name)
    valid_version = validate_version(version)
    if not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)
    if valid_platform == "linux":
        return build_linux_package(
            repo_root,
            output_dir,
            valid_version,
            dry_run=dry_run,
            bundle_binary=bundle_binary,
            pyinstaller_bin=pyinstaller_bin,
        )
    if valid_platform == "macos":
        return build_macos_package(
            repo_root,
            output_dir,
            valid_version,
            dry_run=dry_run,
            bundle_binary=bundle_binary,
            pyinstaller_bin=pyinstaller_bin,
        )
    return build_windows_package(
        repo_root,
        output_dir,
        valid_version,
        dry_run=dry_run,
        bundle_binary=bundle_binary,
        pyinstaller_bin=pyinstaller_bin,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build native packages for Toingg Jarvis.")
    parser.add_argument("--platform", required=True, choices=SUPPORTED_PLATFORMS)
    parser.add_argument("--version", required=True, help="Semantic version (e.g. 1.0.0)")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--output-dir", default="dist")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--bundle-binary",
        action="store_true",
        help="Bundle a standalone PyInstaller executable instead of raw Python source files.",
    )
    parser.add_argument(
        "--pyinstaller-bin",
        default=None,
        help="Optional explicit path to the pyinstaller executable.",
    )
    args = parser.parse_args(argv)

    res = build_package(
        repo_root=Path(args.repo_root),
        output_dir=Path(args.output_dir),
        platform_name=args.platform,
        version=args.version,
        dry_run=args.dry_run,
        bundle_binary=args.bundle_binary,
        pyinstaller_bin=args.pyinstaller_bin,
    )
    print(
        json.dumps(
            {
                "platform": res.platform,
                "version": res.version,
                "output_dir": res.output_dir,
                "artifacts": list(res.artifacts),
                "dry_run": res.dry_run,
                "bundle_binary": res.bundle_binary,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
