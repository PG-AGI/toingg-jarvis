# Native packages

Use the package for your system from [GitHub Releases](https://github.com/PG-AGI/toingg-jarvis/releases) when available. Each package includes Python, the launcher, both HTML views and the Playwright driver. You still need an internet connection, a Toingg API key, a working microphone and a desktop browser such as Chrome for normal use.

| System | Install and launch | Default settings folder |
| --- | --- | --- |
| Windows x64 | Run `Jarvis-<version>-windows-x64.exe` for the current user, then choose **Toingg Jarvis** in Start. | `%APPDATA%\Toingg Jarvis` |
| Debian 12+ or Ubuntu 22.04+, amd64 | From the download directory, run `sudo apt install ./toingg-jarvis_<version>_amd64.deb` with the actual filename. Open **Toingg Jarvis** in the app menu. | `$XDG_CONFIG_HOME/toingg-jarvis` or `~/.config/toingg-jarvis` |
| macOS | Choose the ZIP for your processor, unpack it and drag **Jarvis.app** to Applications. Launch it to open the interactive setup in Terminal. | `~/Library/Application Support/Toingg Jarvis` |

On first launch, decide whether to download Playwright Chromium for browser automation. Then follow the existing API key prompt. To download or update Chromium later, run the executable below with `--install-chromium`. The driver looks in the same per-user cache as the installer. Linux desktops also need Chromium's system libraries. Keep the terminal open while Jarvis runs. Press Ctrl+C to stop it.

The first run creates **config.json** using the included example and an empty token. If required, set `CAMP_ID` there. Keep this folder private. It contains your API key in plain text, the helper's browser profile and, by default, the Chromium download. Reinstalling or removing the app leaves these files intact. To clear them, quit Jarvis and remove the settings folder. Source launches still use the repository's config.json.

## Offline diagnostic

These commands use a temporary profile, load both web assets and audio modules, run FLAC, exercise settings persistence and verify the helper's command-line parser and Playwright driver. They do not activate a microphone, open a browser or require an account.

```powershell
# Windows PowerShell, default installation
& "$env:LOCALAPPDATA\Programs\Toingg Jarvis\Jarvis.exe" --self-test
```

```sh
# Linux
/opt/toingg-jarvis/Jarvis --self-test

# macOS
/Applications/Jarvis.app/Contents/MacOS/Jarvis --self-test
```

## Build on the target OS

Use a clean checkout, Python 3.12 and a fresh virtual environment. Run all commands from the repository root.

- Windows x64 needs Inno Setup 6. If installed elsewhere, set `ISCC` to the full path of ISCC.exe.
- Ubuntu x64 needs `sudo apt install portaudio19-dev libasound2-dev dpkg-dev python3-dev python3-venv`. CI builds on Ubuntu 22.04 to keep the glibc baseline at 2.35. Building on a newer host can raise the runtime requirement.
- macOS needs Xcode command-line tools and `brew install portaudio flac`. For PyAudio, export `CFLAGS="-I$(brew --prefix portaudio)/include"` and `LDFLAGS="-L$(brew --prefix portaudio)/lib"` before installing dependencies. The installer bundles the native FLAC encoder for the build machine.

```sh
python -m venv .venv
# Activate on macOS/Linux with source .venv/bin/activate
# Activate in Windows PowerShell with .\.venv\Scripts\Activate.ps1
python -m pip install -r installers/requirements.txt
python -m unittest discover -v
python installers/build.py 1.2.3
```

Outputs go to `dist/`. Add `--freeze-only` to stop after testing the standalone executable. Full builds also test an extracted Debian package or an extracted, signature-verified macOS bundle. Windows CI installs its generated setup executable in a temporary directory and runs the installed copy's diagnostic.

## Publishing and trust

[Native packages](../.github/workflows/packages.yml) builds artifacts for packaging-related pull requests and manual runs. Only a numeric version tag such as `v1.2.3` pushed to the upstream repository can publish a release, and all three builds must succeed first. The release includes a SHA256SUMS file. Compare the downloaded file with that manifest before installation.

Default builds use ad hoc signing on macOS. To sign locally, set `MAC_SIGN_IDENTITY` to an installed Developer ID Application identity before the build. The workflow does not import signing credentials or notarize the app. Windows installers and Debian packages are unsigned. Operating system policies may block untrusted builds. Follow your organization's software installation policy.
