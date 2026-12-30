"""Project-local effects. No personal library lookup or implicit network access."""

import hashlib
import html
import json
import re
import tempfile
import urllib.parse as url
import urllib.request as http
from pathlib import Path

import numpy as np

import sound_layer as s

KIT = {
    "pulse": 0.85,
    "click": 0.35,
    "wood": 0.42,
    "step": 0.51,
    "whoosh": 0.85,
    "rise": 1.7,
    "air": 2.0,
    "rain": 2.0,
    "crackle": 1.85,
    "wash": 2.0,
    "rustle": 0.72,
    "impact": 1.2,
}
UA = "CineGabAI/1.0 (https://github.com/osalmasan/CineGabAI)"
MAX_BYTES = 12 * 1024 * 1024


def synth(key, seed):
    rng = np.random.default_rng(seed)
    t = np.arange(round(s.RATE * KIT[key])) / s.RATE
    u = t / KIT[key]

    def noise(hz):
        return np.interp(
            t * hz, np.arange(int(t[-1] * hz) + 2), rng.normal(size=int(t[-1] * hz) + 2)
        )

    def hit(delay, hz, decay):
        a = np.maximum(t - delay, 0)
        return np.sin(2 * np.pi * hz * rng.uniform(0.95, 1.05) * a) * np.exp(-decay * a)

    slow = noise(380)
    fast = noise(11000)
    if key == "pulse":
        y = hit(0.035, 69, 18) + 0.57 * hit(0.215, 88, 26) + slow * 0.06 * np.exp(-10 * t)
    elif key == "click":
        y = sum(hit(d, 1480, 180) + fast * 0.6 * np.exp(-abs(t - d) * 200) for d in (0.018, 0.153))
    elif key in ("wood", "step", "impact"):
        hz, tail, grain = {
            "wood": (380, 38, 0.2),
            "step": (108, 20, 0.65),
            "impact": (51, 5, 0.16),
        }[key]
        y = (
            hit(0.03, hz, tail)
            + 0.4 * hit(0.031, hz * 1.78, tail * 2)
            + grain * noise(4700) * np.exp(-abs(t - 0.03) * tail * 1.6)
        )
    elif key in ("rain", "crackle"):
        y = 0.04 * fast + fast * (rng.random(len(t)) < (0.012 if key == "rain" else 0.0005))
        y = np.convolve(y, np.exp(-np.arange(24) / 6), mode="same")
    elif key == "rustle":
        y = fast * abs(noise(23)) * np.sin(np.pi * u) ** 2
    else:
        shape = {"air": 0.45, "wash": 1.4, "whoosh": 5, "rise": 2}[key]
        env = u**3 if key == "rise" else np.sin(np.pi * u) ** shape
        y = (slow + 0.25 * noise(2600) + fast * (0.4 if key == "wash" else 0.09)) * env
    y *= np.minimum(1, np.minimum(t / 0.006, (1 - u) * 18))
    return np.column_stack((y, 0.92 * y + 0.08 * np.roll(y, 12))) * (0.74 / abs(y).max())


def catalog(root):
    p = root / "catalog.json"
    return s.load(p) if p.exists() else {}


def store(root, x, source, license, credit=None, tag=None):
    root.mkdir(parents=True, exist_ok=True)
    db = catalog(root)
    key = hashlib.sha256(source.encode()).hexdigest()[:16]
    p = root / (key + ".wav")
    if key not in db:
        s.write(p, x)
        db[key] = {
            "id": key,
            "source": source,
            "license": license,
            "credit": credit,
            "file": p.name,
            "sha": s.digest(p),
            "tag": tag,
            "z": None,
        }
        s.save(root / "catalog.json", db)
    return checked(root, db[key])


def checked(root, r):
    p = s.clear(root, r)
    if s.digest(p) != r["sha"]:
        raise ValueError("Cached effect changed")
    return {**r, "path": str(p)}


def accept(root, key, tag):
    db = catalog(root)
    row = checked(root, db[key])
    if tag not in (*KIT, "motor", "traffic") or row["license"] == "generated":
        raise ValueError("Choose a reviewed recording and a supported intent")
    db[key]["tag"] = tag
    s.save(root / "catalog.json", db)
    return {"id": key, "intent": tag}


def harvest(root, clip):
    x = s.decode(clip, 120)
    windows = []
    for start in range(0, len(x) - 36000 + 1, 12000):
        a = x[start : start + 36000]
        peak = float(abs(a).max())
        rms = float(np.mean(a * a) ** 0.5)
        if 0.0004 < rms and peak < 0.985:
            edge = max(np.mean(a[:1200] ** 2), np.mean(a[-1200:] ** 2)) ** 0.5
            windows.append((min(peak / rms, 9) - edge / rms, start))
    picked = []
    result = []
    for _, start in sorted(windows, reverse=True):
        if any(abs(start - i) < 48000 for i in picked):
            continue
        picked.append(start)
        a = x[start : start + 36000].copy()
        src = f"{clip.name} at {start / s.RATE:g}s " + hashlib.sha256(a.tobytes()).hexdigest()[:16]
        a *= np.minimum(1, np.minimum(np.arange(len(a)), np.arange(len(a))[::-1]) / 960)[:, None]
        r = store(root, a, src, "user-local")
        result.append({"id": r["id"], "start": start / s.RATE})
        if len(result) == 3:
            break
    return result


def choose(root, tag, used):
    if tag not in (*KIT, "motor", "traffic"):
        return None
    db = catalog(root)
    rows = db.values()
    for r in sorted(rows, key=lambda r: r["license"] != "user-local"):
        if r["tag"] == tag and r["sha"] not in used and r["license"] != "generated":
            return checked(root, r)
    if tag not in KIT:
        return None
    for seed in range(1, len(used) + 2):
        source = f"procedural v1 {tag} seed {seed}"
        key = hashlib.sha256(source.encode()).hexdigest()[:16]
        if key in db:
            r = checked(root, db[key])
        else:
            r = store(root, synth(tag, seed), source, "generated", tag=tag)
        if r["sha"] not in used:
            return r
    raise ValueError("No new variation")


def license_of(link):
    match = re.fullmatch(
        r"https?://creativecommons\.org/(publicdomain/zero/1\.0|licenses/by/(?:[1234]\.0|2\.5))(?:/deed\.[a-z-]+)?/?",
        link or "",
    )
    if match:
        return "CC0" if match[1].startswith("public") else "CC-BY"


def safe(link, provider):
    host, prefix = {
        "freesound": ("cdn.freesound.org", "/previews/"),
        "commons": ("upload.wikimedia.org", "/wikipedia/commons/"),
    }.get(provider, ("", ""))
    u = url.urlsplit(link)
    path = url.unquote(u.path)
    return bool(
        host
        and u.scheme == "https"
        and u.netloc == host
        and path.startswith(prefix)
        and ".." not in path.split("/")
        and Path(path).suffix.lower() in (".wav", ".ogg", ".oga", ".flac", ".mp3")
    )


class Direct(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read(link):
    with http.build_opener(Direct).open(
        http.Request(link, headers={"User-Agent": UA}), timeout=20
    ) as res:
        data = res.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Download exceeds 12 MiB")
    return data


def lookup(provider, term):
    if provider == "freesound":
        params = {"q": term, "source": "freesound", "license": "cc0,by", "page_size": 20}
        obj = json.loads(read("https://api.openverse.org/v1/audio/?" + url.urlencode(params)))
        for r in obj.get("results", []):
            if r["source"] == "freesound" and not r.get("mature") and r.get("category") != "music":
                yield (
                    r["title"],
                    r.get("creator"),
                    r["foreign_landing_url"],
                    r["url"],
                    r.get("license_url"),
                )
    else:
        params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": term + " filetype:audio",
            "gsrnamespace": 6,
            "gsrlimit": 10,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size|mime",
        }
        obj = json.loads(
            read(
                "https://commons.wikimedia.org/w/api.php?"
                + url.urlencode(params, quote_via=url.quote)
            )
        )
        if "error" in obj:
            raise ValueError(obj["error"]["code"])
        for item in obj.get("query", {}).get("pages", {}).values():
            for r in item.get("imageinfo", []):
                m = r.get("extmetadata", {})
                if r["size"] <= MAX_BYTES and (
                    r["mime"].startswith("audio/") or r["mime"] == "application/ogg"
                ):
                    artist = html.unescape(
                        re.sub("<[^>]*>", "", m.get("Artist", {}).get("value", ""))
                    )
                    yield (
                        item["title"],
                        artist,
                        r["descriptionurl"],
                        r["url"],
                        m.get("LicenseUrl", {}).get("value"),
                    )


def discover(root, provider, term, *, cached_only=False):
    if term not in KIT and term not in (
        "clock ticking",
        "footsteps",
        "water splash",
        "wind",
        "traffic",
        "heartbeat",
    ):
        raise ValueError("Search only a supported nonmusical effect")
    key = root / (provider + "-" + term.replace(" ", "-") + ".json")
    if key.exists():
        return s.load(key)
    if cached_only:
        raise ValueError("Discover and review the source before fetching")
    rows = []
    for title, author, page, link, license_url in lookup(provider, term):
        kind = license_of(license_url)
        if not kind or not title or not author or not author.strip() or not safe(link, provider):
            continue
        if re.search(
            r"LL-Q|pronunciation|music|song|melody|guitar|piano|vocals?|soundtrack|remix|choir|anthem",
            title,
            re.IGNORECASE,
        ):
            continue
        rows.append(
            {
                "provider": provider,
                "title": title,
                "author": author,
                "page": page,
                "url": link,
                "license": kind,
                "terms": license_url,
            }
        )
        if len(rows) == 3:
            break
    if rows:
        s.save(key, rows)
    return rows


def fetch(root, r):
    if (
        not r["author"].strip()
        or not safe(r["url"], r["provider"])
        or not license_of(r["terms"])
        or license_of(r["terms"]) != r["license"]
    ):
        raise ValueError("Unverified source")
    source = r["page"] + " " + r["url"]
    credit = (
        f"{r['title']} by {r['author']} | {r['page']} | {r['terms']} | excerpt, faded and mixed"
    )
    for item in catalog(root).values():
        if item["source"] == source and item["credit"] == credit:
            return checked(root, item)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "clip"
        f.write_bytes(read(r["url"]))
        x = s.decode(f, 8)
    return store(root, x, source, r["license"], credit)


def arguments(sub):
    zero = sub.add_parser("zero", help="Private project cache without any registered libraries")
    zero.add_argument("folder", type=Path)
    cmds = zero.add_subparsers(dest="action", required=True)
    cmds.add_parser("kit")
    cmds.add_parser("extract").add_argument("clip", type=Path)
    accept = cmds.add_parser("accept")
    accept.add_argument("id")
    accept.add_argument("intent", choices=[*KIT, "motor", "traffic"])
    for action in ("discover", "fetch"):
        web = cmds.add_parser(action)
        web.add_argument("provider", choices=["freesound", "commons"])
        web.add_argument("term")
        if action == "fetch":
            web.add_argument("number", type=int, choices=[1, 2, 3])
            web.add_argument("--confirmed-sfx", action="store_true", required=True)
    for action in ("plan", "mix"):
        p = cmds.add_parser(action)
        p.add_argument("plan", type=Path)
        if action == "plan":
            p.add_argument(
                "--save", type=Path, help="Write a new draft with selected IDs for review"
            )
        if action == "mix":
            p.add_argument("video", type=Path)
            p.add_argument("out", type=Path)


def intent(cue):
    # HyperFrames reports describe visual intent, never turn ordinary cuts into automatic hits.
    return cue.get(
        "intent",
        {
            "grid": "click",
            "split": "click",
            "album": "rustle",
            "shutter": "click",
            "route": "rustle",
            "whip": "whoosh",
            "tides": "wash",
            "ripple": "wash",
            "ember": "crackle",
            "burn": "crackle",
            "zoom": "rise",
            "flash": "click",
        }.get(cue.get("origin")),
    )


def propose(root, plan):
    used = set()
    rows = []
    for cue in plan["cues"]:
        tag = intent(cue)
        r = choose(root, tag, used)
        if r:
            used.add(r["sha"])
        rows.append(
            {
                "frame": cue["frame"],
                "intent": tag,
                "id": r["id"] if r else None,
                "source": r["license"] if r else "silence",
            }
        )
    return rows


def mix(root, plan, video, out):
    def select(cue, used):
        r = choose(root, intent(cue), used)
        if "id" not in cue or cue["id"] != (r["id"] if r else None):
            raise ValueError("Review the current plan and lock each id before mixing")
        return r

    report = s.build(video, plan, out, selector=select)
    events = s.load(out / "ledger.json")["events"]
    credits = [r["credit"] for r in events if r["credit"]]
    (out / "credits.txt").write_text("\n".join(dict.fromkeys(credits)))
    return report


def run(a):
    root = a.folder.expanduser().resolve()
    if a.action == "kit":
        return list(KIT)
    if a.action == "extract":
        return harvest(root, a.clip)
    if a.action == "accept":
        return accept(root, a.id, a.intent)
    if a.action in ("discover", "fetch"):
        rows = discover(root, a.provider, a.term, cached_only=a.action == "fetch")
        if a.action == "discover":
            return [{k: r[k] for k in ("title", "page", "license", "author")} for r in rows]
        if a.number > len(rows):
            raise ValueError("Missing search result")
        row = fetch(root, rows[a.number - 1])
        return {"id": row["id"], "credit": row["credit"]}
    plan = s.load(a.plan)
    if a.action == "plan":
        rows = propose(root, plan)
        if a.save:
            for cue, row in zip(plan["cues"], rows, strict=True):
                cue["id"] = row["id"]
            with a.save.open("x") as f:
                json.dump(plan, f, indent=2)
        return rows
    return mix(root, plan, a.video, a.out)
