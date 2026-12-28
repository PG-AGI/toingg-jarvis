# Cross-Platform Packaging and Native Installers

Toingg Jarvis includes a reproducible packaging CLI (`packaging/build_package.py`), runtime dependency manifest (`requirements.txt`), writable per-user config directory fallback in `jarvis_launcher.py`, and an automated GitHub Actions release workflow (`.github/workflows/release-packages.yml`) targeting Windows, Linux, and macOS.

## Standalone Binary Builds (`--bundle-binary`)

Install PyInstaller and runtime dependencies first:

```bash
python3 -m pip install pyinstaller -r requirements.txt
```

### Linux (.deb)
```bash
python3 packaging/build_package.py --platform linux --version 1.0.0 --output-dir dist --bundle-binary
```
Builds a standalone PyInstaller `--onedir` binary, installs it under `/opt/toingg-jarvis`, adds `/usr/bin/toingg-jarvis` and a `.desktop` launcher, and runs `dpkg-deb` to produce `dist/toingg-jarvis_1.0.0_amd64.deb`.

### macOS (.app / .dmg)
```bash
python3 packaging/build_package.py --platform macos --version 1.0.0 --output-dir dist --bundle-binary
```
Creates `dist/Toingg Jarvis.app` with `Contents/Info.plist`, `NSMicrophoneUsageDescription`, and the standalone executable under `Contents/MacOS/`. On macOS, wrap the bundle in a `.dmg` via `hdiutil` (automated in CI).

### Windows (.exe via Inno Setup)
```bash
python packaging/build_package.py --platform windows --version 1.0.0 --output-dir dist --bundle-binary
iscc dist/toingg-jarvis-1.0.0.iss
```
Stages the standalone Windows executable and generates `dist/toingg-jarvis-1.0.0.iss` with relative `Source:` paths and `OutputDir=.`, producing `dist/toingg-jarvis-1.0.0-setup.exe`.

## Per-User Configuration Path

When installed into a read-only system directory (such as `/opt/toingg-jarvis` or `C:\Program Files\Toingg Jarvis`) or running as a frozen binary, `jarvis_launcher.py` automatically stores `config.json` in a writable per-user directory:
- Linux: `$XDG_CONFIG_HOME/toingg-jarvis/config.json` (or `~/.config/toingg-jarvis/config.json`)
- macOS: `~/Library/Application Support/ToinggJarvis/config.json`
- Windows: `%APPDATA%\ToinggJarvis\config.json`

## Automated Releases

Push a semantic version tag (`v1.0.0`) or trigger the **Build Cross-Platform Installers** workflow manually via GitHub Actions to run unit tests and upload standalone `.deb`, `.dmg`, and `.exe` installers.
