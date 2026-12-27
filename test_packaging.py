import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import jarvis_launcher as launcher
from installers import build, entry


class PackagingTests(unittest.TestCase):
    def test_numeric_release_tags(self):
        self.assertEqual(build.parse_version("v1.2.3"), "1.2.3")
        self.assertEqual(build.parse_version("0.1.10"), "0.1.10")
        for value in ("v1", "1.2.3-rc1", "../v1.2.3", "1.2.3\n", "1.2.3;cmd"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                build.parse_version(value)

    def test_source_paths_are_unchanged(self):
        self.assertEqual(launcher.settings_directory(), Path(launcher.__file__).parent)
        self.assertEqual(launcher.browser_client_command(), [sys.executable, launcher.BROWSER_CLIENT])

    @patch.object(launcher, "_FROZEN", True)
    def test_frozen_settings_follow_user_profile(self):
        home = Path.home()
        paths = {
            "win32": home / "Roaming" / "Toingg Jarvis",
            "darwin": home / "Library" / "Application Support" / "Toingg Jarvis",
            "linux": home / "xdg" / "toingg-jarvis",
        }
        with patch.dict(os.environ, APPDATA=str(home / "Roaming"), XDG_CONFIG_HOME=str(home / "xdg")):
            for system, directory in paths.items():
                with self.subTest(system=system), patch.object(sys, "platform", system):
                    self.assertEqual(launcher.settings_directory(), directory)

    def test_first_launch_starts_blank_and_upgrades_preserve_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "New Profile" / "config.json"
            with patch.object(launcher, "CONFIG_FILE", config):
                self.assertTrue(launcher.prepare_config())
                self.assertEqual(launcher._load_token(), "")
                launcher._save_token("example")
                saved = config.read_bytes()
                self.assertFalse(launcher.prepare_config())
                self.assertEqual(config.read_bytes(), saved)
                self.assertTrue(json.loads(saved)["WS_URL"])
                self.assertEqual(launcher._load_token(), "example")

    @patch.object(launcher, "_FROZEN", True)
    def test_frozen_helper_receives_separate_profile(self):
        config = Path("Test User") / "config.json"
        with patch.object(launcher, "CONFIG_FILE", config):
            self.assertEqual(launcher.browser_client_command(), [
                sys.executable, "--browser-client", "--user-data-dir", str(config.parent / "browser-profile")
            ])

    def test_browser_download_and_runtime_share_a_writable_path(self):
        config = Path("Test User") / "config.json"
        with patch.dict(os.environ, clear=True):
            entry.configure_browser_cache(config)
            self.assertEqual(os.environ["PLAYWRIGHT_BROWSERS_PATH"], str(config.parent / "ms-playwright"))
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "custom"
            entry.configure_browser_cache(config)
            self.assertEqual(os.environ["PLAYWRIGHT_BROWSERS_PATH"], "custom")

    def test_finder_opens_a_terminal_before_first_launch(self):
        with patch.object(sys, "argv", ["Jarvis"]), patch.object(sys, "platform", "darwin"), \
                patch.object(sys, "stdin", None), patch.object(entry.subprocess, "run") as run:
            entry.main()
        script = Path(sys.executable).parent.parent / "Resources/Start.command"
        run.assert_called_once_with(["/usr/bin/open", "-a", "Terminal", str(script)], check=True)


if __name__ == "__main__":
    unittest.main()
