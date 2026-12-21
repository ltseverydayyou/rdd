import json
import re
from datetime import datetime, timezone
from pathlib import Path
from update_android_cache import refresh_android
from update_android_releases import refresh_releases

root = Path("api/versions")
tmp = root / ".tmp"
now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
version_pattern = re.compile(r"^version-[0-9a-fA-F]{8,}$")

def load(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default

def valid_version(value):
    return isinstance(value, str) and bool(version_pattern.fullmatch(value))

weao_current = load(root / "current.json")
refresh_android(root, weao_current)
weao_future = load(root / "future.json")
weao_past = load(root / "past.json")
existing_history = load(root / "history.json", {})

binary_meta = {
    "WindowsPlayer": ("Windows", False),
    "WindowsStudio64": ("Windows", True),
    "MacPlayer": ("Mac", False),
    "MacStudio": ("Mac", True),
}

current = {}
previous = {}
future = {}
history = {key: list(existing_history.get(key, [])) for key in binary_meta}

def version_entry(version, date=None, source=None, display_version=None, bootstrapper_version=None):
    if not valid_version(version):
        return None
    entry = {
        "version": version.lower(),
        "date": date,
        "source": source,
    }
    if display_version:
        entry["displayVersion"] = display_version
    if bootstrapper_version:
        entry["bootstrapperVersion"] = bootstrapper_version
    return entry

for binary, (platform, is_studio) in binary_meta.items():
    official = load(tmp / f"{binary}.json")
    official_version = official.get("clientVersionUpload")
    fallback_version = weao_current.get(platform)
    current[binary] = version_entry(
        official_version if valid_version(official_version) else fallback_version,
        weao_current.get(f"{platform}Date"),
        "roblox-clientsettings" if valid_version(official_version) else "weao-current",
        official.get("version"),
        official.get("bootstrapperVersion"),
    )

    if is_studio:
        previous[binary] = None
        future[binary] = None
    else:
        previous[binary] = version_entry(
            weao_past.get(platform),
            weao_past.get(f"{platform}Date"),
            "weao-past",
        )
        future[binary] = version_entry(
            weao_future.get(platform),
            weao_future.get(f"{platform}Date"),
            "weao-future",
        )

    candidates = []
    if current[binary]:
        candidates.append({
            "version": current[binary]["version"],
            "observedAt": now,
            "source": current[binary]["source"],
        })
    if previous[binary]:
        candidates.append({
            "version": previous[binary]["version"],
            "observedAt": previous[binary].get("date") or now,
            "source": "weao-past",
        })

    merged = candidates + history[binary]
    seen = set()
    deduped = []
    for item in merged:
        version = item.get("version") if isinstance(item, dict) else None
        if not valid_version(version):
            continue
        version = version.lower()
        if version in seen:
            continue
        seen.add(version)
        deduped.append({**item, "version": version})
        if len(deduped) >= 100:
            break
    history[binary] = deduped

android = refresh_releases(root)
if android:
    def android_entry(r):
        return {"version": r["version"], "versionCode": r["versionCode"], "date": r["publishedAt"], "source": "android-runner"}
    current["AndroidPlayer"] = android_entry(android[0])
    previous["AndroidPlayer"] = next((android_entry(r) for r in android[1:] if r["version"] != android[0]["version"]), None)
    future["AndroidPlayer"] = None
    history["AndroidPlayer"] = [{**android_entry(r), "observedAt": r["publishedAt"]} for r in android]

normalized = {
    "schema": 1,
    "generatedAt": now,
    "current": current,
    "previous": previous,
    "future": future,
    "history": history,
}

(root / "index.json").write_text(json.dumps(normalized, separators=(",", ":")) + "\n", encoding="utf-8")
(root / "history.json").write_text(json.dumps(history, separators=(",", ":")) + "\n", encoding="utf-8")
