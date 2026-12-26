import io
import plistlib
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock

from scripts.integrate import integrate
from scripts.verify import GROUP, GUEST, SS, check_side, check_zip, entitlements, executable


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = app = Path(tmp.name)
        self.side = side = app / "Frameworks/SideStoreApp.framework"
        (app / "PlugIns").mkdir()
        (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleURLTypes": [
            {"CFBundleURLSchemes": ["livecontainer"]}]}))
        (app / "Settings.bundle").mkdir()
        (app / "Settings.bundle/Root.plist").write_bytes(plistlib.dumps(
            {"PreferenceSpecifiers": [{"Key": "old"}]}))
        widget = side / "PlugIns/AltWidgetExtension.appex"
        widget.mkdir(parents=True)
        (widget / "Info.plist").write_bytes(plistlib.dumps({}))
        (widget / "AltWidgetExtension").write_bytes(b"fixture")
        (side / "Metadata.appintents").mkdir()
        (side / "Metadata.appintents/extract.actionsdata").write_bytes(
            b"9SideStore20RefreshAllAppsIntentV 9SideStore26RefreshAllAppsWidgetIntentV")
        for name in ("Intents.intentdefinition", "ViewApp.intentdefinition"):
            (side / name).write_text(name)

    def test_integrated_settings_widget_and_shortcuts(self):
        integrate(self.app)
        info = plistlib.loads((self.app / "Info.plist").read_bytes())
        self.assertEqual(info["ALTAppGroups"], [GROUP])
        self.assertEqual([u["CFBundleURLSchemes"][0] for u in info["CFBundleURLTypes"]],
                         ["livecontainer", "sidestore", "sidestore-com.kdt.livecontainer"])
        items = plistlib.loads((self.app / "Settings.bundle/Root.plist").read_bytes())
        old, toggle = items["PreferenceSpecifiers"]
        self.assertEqual(old["Key"], "old")
        self.assertEqual(toggle["Type"], "PSToggleSwitchSpecifier")
        self.assertEqual(toggle["Key"], "LCOpenSideStore")
        widget = self.app / "PlugIns/LiveWidgetExtension.appex"
        self.assertEqual((widget / "LiveWidgetExtension").read_bytes(), b"fixture")
        self.assertFalse((self.side / "PlugIns/AltWidgetExtension.appex").exists())
        actions = (self.app / "Metadata.appintents/extract.actionsdata").read_bytes()
        self.assertEqual(actions.count(b"16SideStoreSupport"), 2)

    def test_changed_intents_stop_packaging(self):
        (self.side / "Metadata.appintents/extract.actionsdata").write_bytes(b"unknown")
        with self.assertRaisesRegex(ValueError, "Missing SideStore intent"):
            integrate(self.app)

    def test_foreign_app_rejected(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as z:
            z.writestr("Payload/Other.app/Info.plist", b"")
            with self.assertRaisesRegex(ValueError, "unexpected app"):
                check_zip(z, SS)

    def test_entitlement_slot(self):
        xml = plistlib.dumps({"com.apple.security.application-groups": [GROUP]})
        slot = struct.pack(">II", 0xFADE7171, len(xml) + 8) + xml
        blob = struct.pack(">5I", 0xFADE0CC0, len(slot) + 20, 1, 5, 20) + slot
        binary = struct.pack("<8I", 0xFEEDFACF, 0x0100000C, 0, 2, 1, 16, 0, 0)
        binary += struct.pack("<4I", 0x1D, 16, 48, len(blob)) + blob
        self.assertIn(GROUP, entitlements(binary)["com.apple.security.application-groups"])

    def test_unconverted_guest_rejected(self):
        z = Mock()
        z.getinfo.return_value.external_attr = 0o100755 << 16
        z.read.side_effect = [plistlib.dumps({"CFBundleExecutable": "SideStore",
                                             "CFBundleIdentifier": "com.SideStore.SideStore"}),
                              struct.pack("<4I", 0xFEEDFACF, 0x0100000C, 0, 2)]
        with self.assertRaisesRegex(ValueError, "Mach-O"):
            executable(z, GUEST, "SideStore", "com.SideStore.SideStore", 6)

    def test_missing_client_headers_rejected(self):
        from unittest.mock import patch
        with patch("scripts.verify.executable", return_value=({"CFBundleName": "SideStore"}, b"old")), \
                patch("scripts.verify.zipfile.ZipFile"), patch("scripts.verify.check_zip"):
            z = Mock()
            z.read.return_value = b"backup"
            with self.assertRaisesRegex(ValueError, "headers missing"):
                check_side(z, True, True)
