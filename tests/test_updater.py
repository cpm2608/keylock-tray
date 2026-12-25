"""Pruebas unitarias para configuración y comprobación de actualizaciones."""

import os
import tempfile
import unittest

from keylock.config import (
    is_autostart_enabled,
    load_config,
    save_config,
    set_autostart_enabled,
)
from keylock.updater import find_matching_asset, is_newer_version, parse_version


class TestUpdater(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(parse_version("v1.0.0"), (1, 0, 0))
        self.assertEqual(parse_version("1.2.10"), (1, 2, 10))
        self.assertEqual(parse_version(""), (0,))

    def test_is_newer_version(self):
        self.assertTrue(is_newer_version("1.1.0", "1.0.0"))
        self.assertTrue(is_newer_version("v2.0.0", "1.9.9"))
        self.assertFalse(is_newer_version("1.0.0", "1.0.0"))
        self.assertFalse(is_newer_version("1.0.0", "1.1.0"))

    def test_find_matching_asset(self):
        assets = [
            {"name": "keylock-tray_1.1.0_all.deb", "browser_download_url": "https://example.com/a.deb"},
            {"name": "keylock-tray-1.1.0-1.noarch.rpm", "browser_download_url": "https://example.com/a.rpm"},
        ]
        self.assertEqual(find_matching_asset(assets, "deb")["name"], "keylock-tray_1.1.0_all.deb")
        self.assertEqual(find_matching_asset(assets, "rpm")["name"], "keylock-tray-1.1.0-1.noarch.rpm")
        self.assertIsNone(find_matching_asset(assets, "unknown"))

    def test_config_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            defaults = load_config(cfg_path)
            self.assertFalse(defaults["auto_update"])
            defaults["auto_update"] = True
            defaults["last_notified_version"] = "1.2.0"
            self.assertTrue(save_config(defaults, cfg_path))
            reloaded = load_config(cfg_path)
            self.assertTrue(reloaded["auto_update"])
            self.assertEqual(reloaded["last_notified_version"], "1.2.0")

    def test_autostart_toggle(self):
        with tempfile.TemporaryDirectory() as tmp:
            desktop_path = os.path.join(tmp, "autostart", "keylock-autostart.desktop")
            self.assertTrue(is_autostart_enabled(desktop_path))
            self.assertTrue(set_autostart_enabled(False, desktop_path))
            self.assertFalse(is_autostart_enabled(desktop_path))
            self.assertTrue(set_autostart_enabled(True, desktop_path))
            self.assertTrue(is_autostart_enabled(desktop_path))


if __name__ == "__main__":
    unittest.main()
