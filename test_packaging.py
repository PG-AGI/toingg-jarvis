import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET
from pathlib import Path

import jarvis_launcher
from packaging.build_package import (
    APP_NAME,
    PACKAGE_NAME,
    PackagingError,
    RUNTIME_FILES,
    build_package,
    detect_debian_arch,
    main,
    render_inno_setup_script,
    validate_platform,
    validate_version,
)


class CrossPlatformPackagingTests(unittest.TestCase):
    def setUp(self):
        self.repo_root = Path(__file__).resolve().parent
        self.tmpdir = tempfile.TemporaryDirectory()
        self.out_dir = Path(self.tmpdir.name) / "dist"

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_validate_version_accepts_semver_and_strips_v_prefix(self):
        self.assertEqual(validate_version("1.0.0"), "1.0.0")
        self.assertEqual(validate_version("v2.3.4-rc.1"), "2.3.4-rc.1")
        for bad in ("", "1.0", "abc", "1.0.0; rm -rf /", "v1.2.3.4"):
            with self.assertRaises(PackagingError):
                validate_version(bad)

    def test_validate_platform_rejects_unknown(self):
        self.assertEqual(validate_platform("LINUX"), "linux")
        self.assertEqual(validate_platform("macos"), "macos")
        self.assertEqual(validate_platform("Windows"), "windows")
        with self.assertRaises(PackagingError):
            validate_platform("freebsd")

    def test_build_linux_package_creates_valid_deb_tree_and_archive(self):
        res = build_package(self.repo_root, self.out_dir, "linux", "v1.2.0")
        self.assertEqual(res.platform, "linux")
        self.assertEqual(res.version, "1.2.0")
        pkg_root = self.out_dir / f"{PACKAGE_NAME}_1.2.0_all"
        control = (pkg_root / "DEBIAN" / "control").read_text(encoding="utf-8")
        self.assertIn(f"Package: {PACKAGE_NAME}", control)
        self.assertIn("Version: 1.2.0", control)
        launcher = pkg_root / "usr" / "bin" / PACKAGE_NAME
        self.assertTrue(launcher.is_file())
        self.assertTrue(bool(launcher.stat().st_mode & stat.S_IXUSR))
        desktop = (pkg_root / "usr" / "share" / "applications" / f"{PACKAGE_NAME}.desktop").read_text(encoding="utf-8")
        self.assertIn(f"Exec=/usr/bin/{PACKAGE_NAME}", desktop)
        for fname in RUNTIME_FILES:
            self.assertTrue((pkg_root / "opt" / PACKAGE_NAME / fname).is_file())
        if shutil.which("dpkg-deb"):
            deb_file = self.out_dir / f"{PACKAGE_NAME}_1.2.0_all.deb"
            self.assertTrue(deb_file.is_file())
            self.assertGreater(deb_file.stat().st_size, 0)
            kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if hasattr(subprocess, "CREATE_NO_WINDOW") else {}
            info = subprocess.run(["dpkg-deb", "--info", str(deb_file)], check=True, capture_output=True, text=True, **kw)
            self.assertIn(f"Package: {PACKAGE_NAME}", info.stdout)

    def test_build_macos_package_creates_valid_app_bundle(self):
        res = build_package(self.repo_root, self.out_dir, "macos", "1.2.0")
        self.assertEqual(res.platform, "macos")
        app_dir = self.out_dir / f"{APP_NAME}.app"
        plist_path = app_dir / "Contents" / "Info.plist"
        self.assertTrue(plist_path.is_file())
        tree = ET.fromstring(plist_path.read_text(encoding="utf-8"))
        self.assertEqual(tree.tag, "plist")
        launcher = app_dir / "Contents" / "MacOS" / PACKAGE_NAME
        self.assertTrue(launcher.is_file())
        self.assertTrue(bool(launcher.stat().st_mode & stat.S_IXUSR))
        for fname in RUNTIME_FILES:
            self.assertTrue((app_dir / "Contents" / "Resources" / fname).is_file())
        macos_data = [
            p for p in (app_dir / "Contents" / "MacOS").rglob("*")
            if p.suffix.lower() in (".html", ".json")
        ]
        self.assertEqual(macos_data, [])

    def test_build_macos_binary_bundle_keeps_data_out_of_contents_macos(self):
        fake_bundle = Path(self.tmpdir.name) / "fake_pyinstaller"
        (fake_bundle / "_internal").mkdir(parents=True)
        (fake_bundle / PACKAGE_NAME).write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        (fake_bundle / "_internal" / "jarvis_web.html").write_text("<html></html>", encoding="utf-8")
        (fake_bundle / "_internal" / "config.example.json").write_text("{}", encoding="utf-8")

        with mock.patch("packaging.build_package.build_pyinstaller_bundle", return_value=fake_bundle):
            res = build_package(self.repo_root, self.out_dir, "macos", "1.2.0", bundle_binary=True)
        self.assertTrue(res.bundle_binary)
        app_dir = self.out_dir / f"{APP_NAME}.app"
        macos_dir = app_dir / "Contents" / "MacOS"
        frameworks_dir = app_dir / "Contents" / "Frameworks" / PACKAGE_NAME
        self.assertTrue((macos_dir / PACKAGE_NAME).is_file())
        self.assertTrue((frameworks_dir / PACKAGE_NAME).is_file())
        self.assertTrue((frameworks_dir / "_internal" / "jarvis_web.html").is_file())
        macos_data = [
            p for p in macos_dir.rglob("*")
            if p.suffix.lower() in (".html", ".json")
        ]
        self.assertEqual(macos_data, [])

    def test_build_windows_package_resolves_relative_source_and_output_dir(self):
        cwd_before = os.getcwd()
        try:
            os.chdir(self.tmpdir.name)
            res = build_package(self.repo_root, Path("dist"), "windows", "1.2.0")
            self.assertEqual(res.platform, "windows")
            iss_path = Path("dist") / f"{PACKAGE_NAME}-1.2.0.iss"
            self.assertTrue(iss_path.is_file())
            iss_text = iss_path.read_text(encoding="utf-8")
            self.assertIn(f"AppName={APP_NAME}", iss_text)
            self.assertIn("AppVersion=1.2.0", iss_text)
            self.assertIn("OutputDir=.", iss_text)
            m = re.search(r'Source:\s*"([^"]+)"', iss_text)
            self.assertIsNotNone(m)
            source_spec = m.group(1)
            self.assertEqual(source_spec, f"{PACKAGE_NAME}-1.2.0-win\\*")
            resolved_dir = (iss_path.parent / source_spec.rstrip("\\*").replace("\\", "/")).resolve()
            self.assertTrue(resolved_dir.is_dir())
            for fname in RUNTIME_FILES:
                self.assertTrue((resolved_dir / fname).is_file())
        finally:
            os.chdir(cwd_before)

    def test_inno_setup_binary_mode_targets_exe(self):
        iss_text = render_inno_setup_script("1.2.0", "toingg-jarvis-1.2.0-win", bundle_binary=True)
        self.assertIn("OutputDir=.", iss_text)
        self.assertIn('Filename: "{app}\\toingg-jarvis.exe"', iss_text)
        self.assertNotIn("JARVIS.bat", iss_text)

    def test_get_config_path_falls_back_to_user_dir_when_frozen_or_readonly(self):
        fake_xdg = Path(self.tmpdir.name) / "xdg_cfg"
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(fake_xdg)}), \
             mock.patch.object(jarvis_launcher._plat, "system", return_value="Linux"), \
             mock.patch.object(sys, "frozen", True, create=True):
            cfg = Path(jarvis_launcher._get_config_path())
            self.assertEqual(cfg, fake_xdg / "toingg-jarvis" / "config.json")
            self.assertTrue(cfg.parent.is_dir())

        ro_dir = Path(self.tmpdir.name) / "ro_install"
        ro_dir.mkdir()
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(fake_xdg)}), \
             mock.patch.object(jarvis_launcher, "_DIR", str(ro_dir)), \
             mock.patch.object(jarvis_launcher._plat, "system", return_value="Linux"), \
             mock.patch("os.access", return_value=False):
            cfg = Path(jarvis_launcher._get_config_path())
            self.assertEqual(cfg, fake_xdg / "toingg-jarvis" / "config.json")

    def test_dry_run_does_not_create_output_directory(self):
        dry_out = Path(self.tmpdir.name) / "never_created"
        res = build_package(self.repo_root, dry_out, "linux", "1.0.0", dry_run=True)
        self.assertTrue(res.dry_run)
        self.assertFalse(dry_out.exists())

    def test_missing_runtime_files_raises_packaging_error(self):
        empty_repo = Path(self.tmpdir.name) / "empty_repo"
        empty_repo.mkdir()
        with self.assertRaises(PackagingError):
            build_package(empty_repo, self.out_dir, "linux", "1.0.0")

    def test_detect_debian_arch(self):
        self.assertEqual(detect_debian_arch(False), "all")
        self.assertIn(detect_debian_arch(True), ("amd64", "arm64"))

    def test_cli_entrypoint_succeeds_with_spaces_in_output_path(self):
        spaced_out = Path(self.tmpdir.name) / "my build dir"
        rc = main([
            "--platform", "macos",
            "--version", "1.0.1",
            "--repo-root", str(self.repo_root),
            "--output-dir", str(spaced_out),
        ])
        self.assertEqual(rc, 0)
        self.assertTrue((spaced_out / f"{APP_NAME}.app" / "Contents" / "Info.plist").is_file())


if __name__ == "__main__":
    unittest.main()
