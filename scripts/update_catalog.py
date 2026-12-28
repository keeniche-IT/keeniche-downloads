#!/usr/bin/env python3
"""Update site/catalog.json from a published GitHub Release.

Run by .github/workflows/update-catalog.yml when a Release is published or
edited. It reads the release (tag, notes, zip asset), downloads the zip to
compute SHA-256 and size, then merges the version into the catalog:
the highest version becomes "latest", all others go to "history".

Per-product catalog options (all optional):
  filename_template  e.g. "K_Pilot_v{version}.zip" - the release must contain
                     exactly this zip name, otherwise the run fails.
  download_base      e.g. "https://dl.keeniche.com/k-pilot/" - public download
                     URL prefix; the catalog and latest.json then point here
                     instead of at GitHub.
A flat <site>/<product-id>/latest.json {version, filename, download_url} is
written for the product, for desktop apps that check for updates.
Each version entry also records its GitHub "tag"; the download proxy
(functions/[product]/[file].js) uses it to find the file, and only serves zips
that are listed in the catalog.

Tag format:   v1.11            -> default product (catalog "default_product",
                                  or the only/first product)
              <product-id>-v1.11 -> that product (id must exist in catalog)
Notes format: bullets in the release description. Optional language headings:
                  ## 中文        ## English
              Without headings, all bullets are treated as Chinese.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

TAG_RE = re.compile(r"^(?:(?P<pid>[A-Za-z0-9][A-Za-z0-9_-]*?)-)?[vV]?(?P<ver>\d+(?:\.\d+){0,3})$")
ZH_HEAD = re.compile(r"^\s*#{0,6}\s*\**\s*(中文|繁體中文|繁体中文|zh|chinese)\s*\**\s*[:：]?\s*$", re.I)
EN_HEAD = re.compile(r"^\s*#{0,6}\s*\**\s*(english|en)\s*\**\s*[:：]?\s*$", re.I)
BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


def log(msg):
    print(msg, flush=True)


def http_get(url, token=None, accept=None):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "keeniche-catalog-updater")
    if accept:
        req.add_header("Accept", accept)
    if token and url.startswith("https://api.github.com/"):
        req.add_header("Authorization", "Bearer " + token)
    return urllib.request.urlopen(req, timeout=120)


def fetch_release(repo, tag, token):
    url = "https://api.github.com/repos/%s/releases/tags/%s" % (repo, tag)
    try:
        with http_get(url, token, "application/vnd.github+json") as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit("ERROR: cannot read release '%s' of %s (HTTP %s)" % (tag, repo, e.code))


def vkey(v):
    return tuple(int(x) for x in str(v).split("."))


def parse_notes(body):
    zh, en, mode = [], [], "zh"
    for raw in (body or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if ZH_HEAD.match(line):
            mode = "zh"
            continue
        if EN_HEAD.match(line):
            mode = "en"
            continue
        if line.startswith("#") or "Full Changelog" in line or line.startswith("```"):
            continue
        item = BULLET.sub("", line).strip()
        if not item:
            continue
        (zh if mode == "zh" else en).append(item[:300])
    return zh[:30], en[:30]


def fmt_size(n):
    mb = n / 1048576.0
    if mb >= 1024:
        return "%.2f GB" % (mb / 1024)
    if mb >= 0.1:
        return "%.2f MB" % mb
    return "%d KB" % max(1, round(n / 1024.0))


def hash_asset(url, allow_local):
    if not (url.startswith("https://") or (allow_local and url.startswith("file://"))):
        raise SystemExit("ERROR: refusing non-https asset URL: " + url)
    h = hashlib.sha256()
    size = 0
    try:
        with http_get(url) as r:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                h.update(chunk)
                size += len(chunk)
    except urllib.error.URLError as e:
        raise SystemExit("ERROR: cannot download asset %s (%s)" % (url, e))
    return h.hexdigest(), size


def pick_product(catalog, pid):
    prods = catalog.get("products", [])
    if not prods:
        raise SystemExit("ERROR: catalog has no products")
    if pid is None:
        pid = catalog.get("default_product") or prods[0]["id"]
    for p in prods:
        if p.get("id") == pid:
            return p
    raise SystemExit("ERROR: product id '%s' from tag is not in catalog. Known: %s"
                     % (pid, ", ".join(p.get("id", "?") for p in prods)))


def merge(product, entry):
    latest = product.get("latest") or {}
    entries = []
    if latest.get("version") and latest.get("url"):
        entries.append(latest)
    entries += [e for e in product.get("history", []) if e.get("version") and e.get("url")]
    entries = [e for e in entries if e["version"] != entry["version"]]
    entries.append(entry)
    entries.sort(key=lambda e: vkey(e["version"]), reverse=True)
    product["latest"] = entries[0]
    product["history"] = entries[1:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.environ.get("REPO", ""))
    ap.add_argument("--tag", required=True)
    ap.add_argument("--catalog", default="site/catalog.json")
    ap.add_argument("--release-json", help="test only: read release JSON from file")
    args = ap.parse_args()
    token = os.environ.get("GITHUB_TOKEN")
    allow_local = os.environ.get("CATALOG_ALLOW_FILE") == "1"

    m = TAG_RE.match(args.tag)
    if not m:
        log("Tag '%s' is not a version tag (expected like v1.11). Nothing to do." % args.tag)
        return 0
    pid, ver = m.group("pid"), m.group("ver")

    if args.release_json:
        with open(args.release_json, encoding="utf-8") as f:
            rel = json.load(f)
    else:
        rel = fetch_release(args.repo, args.tag, token)
    if rel.get("draft") or rel.get("prerelease"):
        log("Release is a draft or pre-release. Nothing to do.")
        return 0

    with open(args.catalog, encoding="utf-8") as f:
        catalog = json.load(f)
    product = pick_product(catalog, pid)

    assets = rel.get("assets", [])
    template = product.get("filename_template")
    if template:
        want = template.replace("{version}", ver)
        matches = [a for a in assets if a.get("name") == want]
        if not matches:
            names = ", ".join(a.get("name", "?") for a in assets) or "(none)"
            raise SystemExit("ERROR: release %s must contain a zip named %s. Found: %s" % (args.tag, want, names))
        asset = matches[0]
    else:
        zips = [a for a in assets if a.get("name", "").lower().endswith(".zip")]
        if not zips:
            raise SystemExit("ERROR: release %s has no .zip asset" % args.tag)
        if len(zips) > 1:
            log("WARNING: several .zip assets, using the first: " + zips[0]["name"])
        asset = zips[0]
    sha, size = hash_asset(asset["browser_download_url"], allow_local)
    base = product.get("download_base")
    public_url = (base.rstrip("/") + "/" + asset["name"]) if base else asset["browser_download_url"]

    published = rel.get("published_at") or rel.get("created_at")
    d = datetime.datetime.strptime(published, "%Y-%m-%dT%H:%M:%SZ") + datetime.timedelta(hours=8)
    zh, en = parse_notes(rel.get("body"))
    notes = {"zh": zh}
    if en:
        notes["en"] = en

    entry = {
        "version": ver,
        "tag": args.tag,
        "filename": asset["name"],
        "date": d.strftime("%Y-%m-%d"),
        "size": fmt_size(size),
        "sha256": sha,
        "url": public_url,
        "notes": notes,
    }
    merge(product, entry)

    # flat file for desktop update checks: <site>/<product-id>/latest.json
    top = product["latest"]
    flat = json.dumps({
        "version": top["version"],
        "filename": top.get("filename") or os.path.basename(top["url"]),
        "download_url": top["url"],
    }, ensure_ascii=False, indent=2) + "\n"
    flat_path = os.path.join(os.path.dirname(os.path.abspath(args.catalog)), product["id"], "latest.json")

    out = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    changed = False
    for path, text in ((args.catalog, out), (flat_path, flat)):
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
        except FileNotFoundError:
            old = None
        if old != text:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            changed = True
    if not changed:
        log("catalog.json and latest.json already up to date.")
        return 0
    log("Updated %s: %s v%s (%s, %s)" % (args.catalog, product["id"], ver, entry["size"], sha[:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
