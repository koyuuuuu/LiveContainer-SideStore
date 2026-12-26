"""Read-only checks for ad-hoc arm64 packages. Does not validate an Apple signature."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import plistlib
import struct
import zipfile

GROUP = "group.com.SideStore.SideStore"
LC = "Payload/LiveContainer.app/"
SS = "Payload/SideStore.app/"
GUEST = LC + "Frameworks/SideStoreApp.framework/"
WIDGET = LC + "PlugIns/LiveWidgetExtension.appex/"
HEADERS = (b"X-Apple-Client-App-Name", b"X-Apple-I-Client-Bundle-Id")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_zip(z, root):
    names = z.namelist()
    require(len(names) == len(set(names)), "duplicate ZIP member")
    require(all(n == "Payload/" or n.startswith(root) for n in names), "unexpected app")
    require(not any(".." in n.split("/") or "\\" in n for n in names), "unsafe ZIP path")
    require(z.testzip() is None, "ZIP CRC failure")


def entitlements(binary):
    # LC_CODE_SIGNATURE → embedded superblob → XML entitlements (slot 5).
    offset = 32
    for _ in range(struct.unpack_from("<I", binary, 16)[0]):
        cmd, size = struct.unpack_from("<II", binary, offset)
        if cmd == 0x1D:
            pos = struct.unpack_from("<I", binary, offset + 8)[0]
            magic, _, count = struct.unpack_from(">III", binary, pos)
            require(magic == 0xFADE0CC0, "bad signature container")
            for i in range(count):
                slot, delta = struct.unpack_from(">II", binary, pos + 12 + i * 8)
                if slot == 5:
                    begin = pos + delta
                    kind, length = struct.unpack_from(">II", binary, begin)
                    require(kind == 0xFADE7171, "bad entitlements blob")
                    return plistlib.loads(binary[begin + 8:begin + length])
        offset += size
    return {}


def executable(z, path, name, bundle_id, kind=2, group=False):
    info = plistlib.loads(z.read(path + "Info.plist"))
    require(info["CFBundleIdentifier"] == bundle_id, path + "bundle identifier")
    require(info["CFBundleExecutable"] == name, path + "executable")
    data = z.read(path + name)
    require(z.getinfo(path + name).external_attr >> 16 & 0o111, name + " executable bit")
    magic, cpu, _, filetype = struct.unpack_from("<IIII", data)
    require((magic, cpu, filetype) == (0xFEEDFACF, 0x0100000C, kind), name + " Mach-O")
    if group:
        groups = entitlements(data).get("com.apple.security.application-groups", [])
        require(GROUP in groups, name + " App Group")
    return info, data


def check_side(z, integrated, strict):
    root = GUEST if integrated else SS
    info, data = executable(z, root, "SideStore", "com.SideStore.SideStore",
                            6 if integrated else 2, group=not integrated)
    require(info["CFBundleName"] == "SideStore", "SideStore CFBundleName")
    with zipfile.ZipFile(io.BytesIO(z.read(root + "SideBackup.ipa"))) as backup:
        path = "Payload/SideBackup.app/"
        check_zip(backup, path)
        executable(backup, path, "SideBackup", "com.SideStore.SideStore.SideBackup")
    markers = all(key in data for key in HEADERS)
    if strict:
        require(markers, "SideSign client identity headers missing")
    return {"version": info["CFBundleShortVersionString"], "identity_headers": markers,
            "binary_sha256": hashlib.sha256(data).hexdigest()}


def check_host(z, strict):
    info, _ = executable(z, LC, "LiveContainer", "com.kdt.livecontainer", group=True)
    require(GROUP in info["ALTAppGroups"], "ALTAppGroups")
    schemes = {v for item in info["CFBundleURLTypes"] for v in item["CFBundleURLSchemes"]}
    require({"livecontainer", "sidestore", "sidestore-com.kdt.livecontainer"} <= schemes, "URL schemes")
    for field in ("INIntentsSupported", "NSUserActivityTypes"):
        require({"RefreshAllIntent", "ViewAppIntent"} <= set(info[field]), field)
    executable(z, LC + "Frameworks/SideStoreSupport.framework/", "SideStoreSupport",
               "com.kdt.livecontainer.SideStoreSupport", 6)
    executable(z, WIDGET, "LiveWidgetExtension", "com.kdt.livecontainer.LiveWidget", group=True)
    for name in ("LaunchAppExtension", "ShareExtension", "LiveProcess"):
        executable(z, LC + "PlugIns/" + name + ".appex/", name, "com.kdt.livecontainer." + name)
    require(not any(n.startswith(GUEST + "PlugIns/AltWidgetExtension.appex/") for n in z.namelist()),
            "duplicate widget")
    guest = plistlib.loads(z.read(GUEST + "LCAppInfo.plist"))
    require(guest["LCDataUUID"] in [c["folderName"] for c in guest["LCContainers"]], "guest container")
    for name in ("Intents.intentdefinition", "ViewApp.intentdefinition"):
        require(z.read(LC + name) and z.read(LC + name) == z.read(GUEST + name), name)
    actions = z.read(LC + "Metadata.appintents/extract.actionsdata")
    for intent in (b"20RefreshAllAppsIntentV", b"26RefreshAllAppsWidgetIntentV"):
        require(b"16SideStoreSupport" + intent in actions and b"9SideStore" + intent not in actions,
                "shortcut metadata")
    items = plistlib.loads(z.read(LC + "Settings.bundle/Root.plist"))["PreferenceSpecifiers"]
    toggle = [e for e in items if e.get("Key") == "LCOpenSideStore"]
    valid = len(toggle) == 1 and toggle[0].get("Type") == "PSToggleSwitchSpecifier"
    if strict:
        require(valid, "SideStore settings toggle")
    return {"version": info["CFBundleShortVersionString"], "settings_toggle": valid,
            "app_groups": True, "schemes": sorted(schemes), "shortcuts": True}


def verify(path, integrated, strict=True):
    with zipfile.ZipFile(path) as z:
        check_zip(z, LC if integrated else SS)
        result = {"ipa_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "zip_crc": True}
        if integrated:
            result["LiveContainer"] = check_host(z, strict)
        else:
            executable(z, SS + "PlugIns/AltWidgetExtension.appex/", "AltWidgetExtension",
                       "com.SideStore.SideStore.AltWidget", group=True)
        result["SideStore"] = check_side(z, integrated, strict)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("side", type=Path)
    parser.add_argument("combined", type=Path, nargs="?")
    parser.add_argument("--reference", action="store_true", help="upstream comparison only")
    parser.add_argument("--converted", type=Path)
    args = parser.parse_args()
    result = {"reference_only": args.reference, "input": verify(args.side, False, not args.reference)}
    if args.combined:
        combined = verify(args.combined, True, not args.reference)
        require(combined["SideStore"]["version"] == result["input"]["SideStore"]["version"], "version mismatch")
        if not args.reference:
            require(args.converted is not None, "missing converted binary")
            digest = hashlib.sha256(args.converted.read_bytes()).hexdigest()
            require(digest == combined["SideStore"]["binary_sha256"], "embedded SideStore changed")
        result["combined"] = combined
    print(json.dumps(result, indent=2))
