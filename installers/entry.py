"""Entry point used only in native packages. Keep source launches unchanged."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def configure_browser_cache(config):
    # Playwright defaults to the read-only executable folder when frozen.
    # Both the download CLI and the helper must see the same per-user cache.
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(config.parent / "ms-playwright"))


def driver():
    import playwright
    directory = Path(playwright.__file__).parent / "driver"
    return [str(directory / ("node.exe" if os.name == "nt" else "node")), str(directory / "package" / "cli.js")]


def check():
    # Stay isolated even if the current user has a configured installation.
    with tempfile.TemporaryDirectory(prefix="Jarvis diagnostic ") as directory:
        for var in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
            os.environ[var] = directory
        import jarvis_launcher as launcher
        import pyaudio
        import speech_recognition
        import websocket

        for path in (launcher.WEB_HTML, launcher.VISUAL_HTML):
            if not Path(path).read_bytes():
                raise RuntimeError("Empty web asset")
        codec = {"darwin": "flac-mac", "win32": "flac-win32.exe", "linux": "flac-linux-x86_64"}
        flac = Path(speech_recognition.__file__).parent / codec[sys.platform]
        subprocess.run([str(flac), "--version"], cwd=directory, check=True, timeout=20)
        print("PASS  Both HTML pages, audio dependencies and FLAC loaded", flush=True)
        config = Path(launcher.CONFIG_FILE)
        if Path(directory) not in config.parents:
            raise RuntimeError("Settings directory escaped the diagnostic profile")
        launcher.prepare_config()
        before = json.loads(config.read_text())
        launcher._save_token("local-fixture")
        launcher.prepare_config()
        if launcher._load_token() != "local-fixture" or not before.get("WS_URL"):
            raise RuntimeError("Settings did not survive initialization")
        print("PASS  Settings created and preserved outside the installation", flush=True)
        helper = subprocess.run(
            launcher.browser_client_command() + ["--help"], cwd=directory,
            capture_output=True, text=True, check=True, timeout=20,
        )
        if "--user-data-dir" not in helper.stdout:
            raise RuntimeError("Helper did not reach its own argument parser")
        subprocess.run(driver() + ["--version"], cwd=directory, check=True, timeout=20)
        print("PASS  Browser helper dispatched once and Playwright driver loaded", flush=True)


def main():
    args = sys.argv[1:]
    if args == ["--self-test"]:
        check()
        return

    import jarvis_launcher as launcher
    configure_browser_cache(launcher.CONFIG_FILE)
    if args[:1] == ["--browser-client"]:
        # In a frozen app sys.executable is Jarvis itself, not a Python interpreter.
        sys.argv = ["browserClient.py", *args[1:]]
        import browserClient
        browserClient.main()
        return
    if args == ["--install-chromium"]:
        subprocess.run(driver() + ["install", "chromium"], check=True)
        return
    if sys.platform == "darwin" and not args and (sys.stdin is None or not sys.stdin.isatty()):
        # Finder does not provide the terminal used by check_api_key().
        script = Path(sys.executable).parent.parent / "Resources" / "Start.command"
        subprocess.run(["/usr/bin/open", "-a", "Terminal", str(script)], check=True)
        return

    if launcher.prepare_config():
        print("Browser automation requires Playwright Chromium (one-time download).")
        if input("Install Chromium now? [y/N] ").strip().lower() in ("y", "yes"):
            subprocess.run(driver() + ["install", "chromium"], check=True)
    launcher.main()


if __name__ == "__main__":
    main()
