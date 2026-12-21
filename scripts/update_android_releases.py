import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.request import Request, urlopen

SOURCE = "https://api.github.com/repos/Roblox-DeployHistory-Updates/android-runner/releases?per_page=100"
BASE = "https://github.com/Roblox-DeployHistory-Updates/android-runner/releases/"
NAME = re.compile(r"^(2\.\d+\.\d+) \((\d+)\)$")
ABI = {"arm64_v8a": "arm64-v8a", "armeabi_v7a": "armeabi-v7a", "x86_64": "x86-64"}


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": "RDD-VersionCache/1.0", "Accept": "application/json"}), timeout=12) as response:
        return json.load(response)


def asset_info(asset, code):
    name = asset.get("name", "")
    url = asset.get("browser_download_url", "")
    if not url.startswith(f"{BASE}download/{code}/") or "/" in name or not name:
        return None
    if name == f"com.roblox.client-{code}.apk":
        kind, abi = "base", None
    elif name == "manifest.json":
        kind, abi = "manifest", None
    else:
        match = re.fullmatch(r"com\.roblox\.client-config\.(arm64_v8a|armeabi_v7a|x86_64)-" + str(code) + r"\.apk", name)
        if not match:
            return None
        kind, abi = "split", ABI[match.group(1)]
    digest = asset.get("digest") or ""
    return {"name": name, "kind": kind, "abi": abi, "size": asset.get("size"),
            "sha256": digest[7:] if re.fullmatch(r"sha256:[a-f0-9]{64}", digest) else None, "url": url}


def release_info(data):
    match = NAME.fullmatch(data.get("name") or "")
    if not match or data.get("draft") or data.get("prerelease"):
        return None
    version, code = match.group(1), int(match.group(2))
    if str(code) != data.get("tag_name"):
        return None
    assets = [info for asset in data.get("assets", []) if (info := asset_info(asset, code))]
    if not any(a["kind"] == "base" for a in assets):
        return None
    return {"version": version, "versionCode": code, "publishedAt": data.get("published_at"),
            "url": f"{BASE}tag/{code}", "assets": sorted(assets, key=lambda a: (a["kind"] != "base", a["name"]))}


def add_manifest(release, cached):
    previous = cached.get(release["versionCode"], {})
    asset = next((a for a in release["assets"] if a["kind"] == "manifest"), None)
    old = next((a for a in previous.get("assets", []) if a["kind"] == "manifest"), {})
    if previous.get("manifest") and asset and old.get("sha256") == asset.get("sha256"):
        release["manifest"] = previous["manifest"]
    elif asset:
        try:
            data = fetch(asset["url"])
            if data.get("package") != "com.roblox.client" or data.get("versionName") != release["version"] or data.get("versionCode") != release["versionCode"]:
                raise ValueError("manifest does not match release")
            release["manifest"] = {k: data[k] for k in ("package", "versionName", "versionCode", "minSdk", "targetSdk", "architectures", "updatedOn") if k in data}
        except (OSError, ValueError, TypeError) as exc:
            print(f"Android manifest {release['version']}: {exc}")
    return release


def refresh_releases(root):
    path = root / "android-releases.json"
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
        cached = {r["versionCode"]: r for r in old.get("releases", [])}
    except (OSError, ValueError, KeyError, TypeError):
        cached = {}
    try:
        raw = fetch(SOURCE)
        if not isinstance(raw, list):
            raise ValueError("invalid release list")
        rows = [r for item in raw if (r := release_info(item))]
        if not rows:
            raise ValueError("no downloadable releases")
        with ThreadPoolExecutor(max_workers=5) as pool:
            rows = list(pool.map(lambda r: add_manifest(r, cached), rows))
        cached.update({r["versionCode"]: r for r in rows})
    except (OSError, ValueError, TypeError) as exc:
        print(f"Android releases: {exc}; retaining saved catalog")
    rows = sorted(cached.values(), key=lambda r: (tuple(map(int, r["version"].split("."))), r["versionCode"]), reverse=True)[:100]
    if not rows:
        return []
    path.write_text(json.dumps({"schema": 1, "source": SOURCE, "generatedAt": datetime.now(timezone.utc).isoformat(), "releases": rows}, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Android release catalog: {len(rows)} versions, latest {rows[0]['version']}")
    return rows
