import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from jarvis_paths import config_path, verify_package


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'Installed Jarvis'
        self.root.mkdir()
        self.pages = [self.root / f'jarvis_{name}.html' for name in ('web', 'visual')]
        for dest in [*self.pages, self.root / 'config.example.json']:
            shutil.copyfile(Path(__file__).resolve().parent / dest.name, dest)
        self.settings = self.root.parent / 'profile' / 'config.json'
        self.settings.parent.mkdir()

    def test_installed_resources_outside_checkout(self):
        self.settings.write_text('existing user settings')
        verify_package(*self.pages, self.settings, True)
        self.assertEqual(self.settings.read_text(), 'existing user settings')
        self.assertEqual(list(self.settings.parent.iterdir()), [self.settings])

    def test_missing_pages(self):
        for index in (0, 1):
            pages = self.pages.copy()
            pages[index] = self.root / 'missing.html'
            with self.assertRaises(FileNotFoundError):
                verify_package(*pages, self.settings, True)

    def test_private_file_rejected(self):
        (self.root / 'config.json').touch()
        with self.assertRaisesRegex(ValueError, 'private'):
            verify_package(*self.pages, self.settings, True)

    def test_bad_sample(self):
        (self.root / 'config.example.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'sample'):
            verify_package(*self.pages, self.settings, True)

    def test_source_layout(self):
        self.assertEqual(config_path(self.root, False), self.root / 'config.json')

    def test_separate_profiles(self):
        for system in ('win32', 'linux', 'darwin'):
            with self.subTest(system=system), patch('sys.platform', system):
                for user in ('alice', 'bob'):
                    home = self.root.parent / system / user
                    with patch.dict(os.environ, LOCALAPPDATA=str(home), XDG_CONFIG_HOME=str(home)), \
                            patch.object(Path, 'home', return_value=home):
                        cfg = config_path(self.root, True)
                        self.assertIn(home, cfg.parents)
                        self.assertFalse(cfg.exists())
                        cfg.write_text(user)
                        self.assertEqual(config_path(self.root, True).read_text(), user)
