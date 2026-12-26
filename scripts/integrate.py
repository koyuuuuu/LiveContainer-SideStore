"""Move the widget and expose the embedded SideStore's settings and intents."""

import plistlib
import shutil
from pathlib import Path


def update_plist(path, changes):
    data = plistlib.loads(path.read_bytes())
    data.update(changes)
    path.write_bytes(plistlib.dumps(data, fmt=plistlib.FMT_BINARY))


def integrate(app):
    side = app / "Frameworks/SideStoreApp.framework"
    widget = app / "PlugIns/LiveWidgetExtension.appex"
    (side / "PlugIns/AltWidgetExtension.appex").rename(widget)
    (widget / "AltWidgetExtension").rename(widget / "LiveWidgetExtension")
    update_plist(widget / "Info.plist", {
        "CFBundleIdentifier": "com.kdt.livecontainer.LiveWidget",
        "CFBundleExecutable": "LiveWidgetExtension",
    })

    info = app / "Info.plist"
    urls = plistlib.loads(info.read_bytes())["CFBundleURLTypes"]
    for suffix, scheme in [("sidestore", "sidestore"),
                           ("sidestorebackup", "sidestore-com.kdt.livecontainer")]:
        urls.append({"CFBundleURLName": f"com.kdt.livecontainer.{suffix}urlscheme",
                     "CFBundleURLSchemes": [scheme]})
    intents = ["RefreshAllIntent", "ViewAppIntent"]
    update_plist(info, {
        "ALTAppGroups": ["group.com.SideStore.SideStore"],
        "CFBundleURLTypes": urls,
        "INIntentsSupported": intents,
        "NSUserActivityTypes": intents,
    })
    settings = app / "Settings.bundle/Root.plist"
    items = plistlib.loads(settings.read_bytes())["PreferenceSpecifiers"]
    items.append({"Type": "PSToggleSwitchSpecifier", "Title": "Open SideStore",
                  "Key": "LCOpenSideStore", "DefaultValue": False})
    update_plist(settings, {"PreferenceSpecifiers": items})

    for name in ("Intents.intentdefinition", "ViewApp.intentdefinition"):
        shutil.copy2(side / name, app / name)
    metadata = app / "Metadata.appintents"
    shutil.copytree(side / metadata.name, metadata, dirs_exist_ok=True)
    actions = metadata / "extract.actionsdata"
    data = actions.read_bytes()
    for intent in (b"20RefreshAllAppsIntentV", b"26RefreshAllAppsWidgetIntentV"):
        if b"9SideStore" + intent not in data:
            raise ValueError(f"Missing SideStore intent {intent!r}")
        data = data.replace(b"9SideStore" + intent, b"16SideStoreSupport" + intent)
    actions.write_bytes(data)


if __name__ == "__main__":
    integrate(Path("Payload/LiveContainer.app"))
