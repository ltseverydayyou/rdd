import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

GITHUB = "https://api.github.com/repos/Roblox-DeployHistory-Updates/android-runner/releases/latest"
UPTODOWN = "https://roblox.en.uptodown.com/android"
WEAO = "https://weao.xyz/api/versions/current"
PATTERN = re.compile(r"2\.\d+\.\d+")


def fetch(url):
    req = Request(url, headers={"User-Agent": "RDD-VersionCache/1.0", "Accept": "*/*"})
    with urlopen(req, timeout=10) as response:
        return response.read(2_000_000).decode("utf-8")


def version_key(value):
    return tuple(map(int, value.split("."))) if isinstance(value, str) and PATTERN.fullmatch(value) else ()


def timestamp(value):
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except (ValueError, AttributeError, TypeError):
        return None


def github():
    data = json.loads(fetch(GITHUB))
    version = re.search(r"(?m)^version name: (2\.\d+\.\d+)\s*$", data.get("body") or "")
    name = re.fullmatch(r"(2\.\d+\.\d+) \(\d+\)", data.get("name") or "")
    if not version or not name or version.group(1) != name.group(1) or data.get("prerelease") or data.get("draft"):
        raise ValueError("unexpected release metadata")
    return {"version": version.group(1), "timestamp": timestamp(data.get("published_at")),
            "versionCode": int(data["tag_name"]), "source": "android-runner", "sourceUrl": GITHUB}


def uptodown():
    html = fetch(UPTODOWN)
    match = re.search(r'"softwareVersion"\s*:\s*"(2\.\d+\.\d+)"', html)
    if not match:
        raise ValueError("missing softwareVersion")
    return {"version": match.group(1), "timestamp": None, "source": "uptodown", "sourceUrl": UPTODOWN}


def refresh_android(root, current):
    path = root / "android.json"
    candidates = []
    for getter in (github, uptodown):
        try:
            candidates.append(getter())
        except (OSError, ValueError, KeyError) as exc:
            print(f"Android {getter.__name__}: {exc}")
    response = current.get("AndroidResponse")
    if isinstance(response, dict) and version_key(response.get("version")):
        candidates.append({"version": response["version"], "timestamp": response.get("timestamp"),
                           "source": "weao-current", "sourceUrl": WEAO})
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(cached, dict) and version_key(cached.get("version")):
            candidates.append(cached)
    except (OSError, ValueError):
        pass
    candidates = [item for item in candidates if version_key(item.get("version"))]
    if not candidates:
        print("Android: no valid version available; retaining existing cache")
        return
    best = max(candidates, key=lambda item: version_key(item["version"]))
    best = dict(best)
    best["checkedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    path.write_text(json.dumps(best, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Android: {best['version']} ({best['source']})")
    current["Android"] = best["version"]
    current["AndroidResponse"] = {k: best[k] for k in ("version", "timestamp", "source") if k in best}
    stamp = best.get("timestamp")
    if isinstance(stamp, (int, float)):
        current["AndroidDate"] = datetime.fromtimestamp(stamp, timezone.utc).strftime("%m/%d/%Y, %I:%M:%S %p UTC")
    else:
        current.pop("AndroidDate", None)
    (root / "current.json").write_text(json.dumps(current, separators=(",", ":")) + "\n", encoding="utf-8")
