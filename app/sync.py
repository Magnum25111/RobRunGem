"""Fælles rettelser: udgiveren (Magnus) deler sine rettelser, alle andre henter dem automatisk.

Hvordan:
  * Rettelserne (sets/items + egne ikoner) ligger som en pakke på en særlig GitHub-udgivelse med tagget "data".
  * Alle programmer kigger efter en nyere pakke ved start og hvert 10. minut (med læse-nøglen, der følger med
    programmet). Nyere pakke -> hentes til mappen "faelles", og programmet indlæser den selv.
  * Kun udgiveren kan dele: det kræver en "udgiver-nøgle", som kun ligger på udgiverens egen PC
    (%APPDATA%\\RobRunGem\\udgiver.json). Den følger aldrig med programmet.
"""
import hashlib
import io
import json
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import paths
import recognizer as R

TAG = "data"
PUBLISHER_FILE = os.path.join(paths.USERDIR or paths.HERE, "udgiver.json")
REV_FILE = os.path.join(paths.SHARED, "rev.json")
API = "https://api.github.com"


# ---------------------------------------------------------------- http
class _NoAuthOnOtherHost(urllib.request.HTTPRedirectHandler):
    """Nøglen må kun sendes til GitHub selv, ikke til download-serveren GitHub sender videre til."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlparse(newurl).hostname != urllib.parse.urlparse(req.full_url).hostname:
            for k in list(new.headers):
                if k.lower() == "authorization":
                    del new.headers[k]
            new.unredirected_hdrs.pop("Authorization", None)
        return new


_opener = urllib.request.build_opener(_NoAuthOnOtherHost)


def http(method, url, token=None, data=None, ctype=None, accept="application/vnd.github+json", timeout=20):
    h = {"User-Agent": "RobRunGem", "Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        h["Authorization"] = "Bearer " + token
    if ctype:
        h["Content-Type"] = ctype
    if isinstance(data, (dict, list)):
        data = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    with _opener.open(req, timeout=timeout) as r:
        return r.read()


def source():
    """(repo, læse-nøgle) fra update_source.json, der følger med programmet."""
    for p in (os.environ.get("ROBRUN_SOURCE"), os.path.join(paths.ROOT, "update_source.json")):
        if p and os.path.exists(p):
            try:
                d = json.load(open(p, encoding="utf-8"))
                if d.get("repo"):
                    return d["repo"], d.get("token")
            except Exception:
                pass
    return None, None


def _release(repo, token):
    try:
        return json.loads(http("GET", "%s/repos/%s/releases/tags/%s" % (API, repo, TAG), token))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def local_rev():
    try:
        return json.load(open(REV_FILE, encoding="utf-8"))
    except Exception:
        return {"rev": 0}


# ---------------------------------------------------------------- hent (alle)
def check(force=False):
    """Henter nyeste fælles rettelser, hvis der er nye. Returnerer tekst til status, eller None."""
    repo, token = source()
    if not repo:
        return None
    rel = _release(repo, token)
    if not rel:
        return None
    assets = {a["name"]: a for a in rel.get("assets", [])}
    if "data.json" not in assets:
        return None
    man = json.loads(http("GET", assets["data.json"]["url"], token, accept="application/octet-stream"))
    have = local_rev()
    if not force and int(man["rev"]) <= int(have.get("rev", 0)):
        return None
    z = http("GET", assets[man["zip"]]["url"], token, accept="application/octet-stream", timeout=60)
    if hashlib.sha256(z).hexdigest() != man["sha256"]:
        raise RuntimeError("fælles rettelser var beskadigede")
    work = paths.SHARED + ".tmp"
    shutil.rmtree(work, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        for n in zf.namelist():           # kun forventede filer, ingen stier udenfor mappen
            if n.startswith("/") or ".." in n.split("/") or not (n == "collections.json" or n.startswith("ikoner/")):
                continue
            dest = os.path.join(work, *n.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if not n.endswith("/"):
                with open(dest, "wb") as f:
                    f.write(zf.read(n))
    os.makedirs(work, exist_ok=True)
    json.dump({"rev": man["rev"], "date": man.get("date"), "note": man.get("note", "")},
              open(os.path.join(work, "rev.json"), "w", encoding="utf-8"))
    shutil.rmtree(paths.SHARED, ignore_errors=True)
    os.replace(work, paths.SHARED)
    return "Fælles rettelser opdateret (nr. %s)" % man["rev"]


# ---------------------------------------------------------------- udgiv (kun udgiveren)
def publisher_token():
    try:
        return json.load(open(PUBLISHER_FILE, encoding="utf-8")).get("token")
    except Exception:
        return None


def save_publisher_token(tok):
    os.makedirs(os.path.dirname(PUBLISHER_FILE), exist_ok=True)
    json.dump({"token": tok.strip()}, open(PUBLISHER_FILE, "w", encoding="utf-8"))


def remove_publisher_token():
    try:
        os.remove(PUBLISHER_FILE)
    except OSError:
        pass


def build_package():
    """Pakker dine rettelser: sets/items (din liste, ellers den fælles) + alle ikoner (fælles + dine)."""
    buf = io.BytesIO()
    icons = {}
    for d, lst in ((R.SHARED_ICONS, R.load_shared_icons()), (R.USER_ICONS, R.load_user_icons())):
        for c in lst:
            p = os.path.join(d, c["file"])
            if os.path.exists(p):
                icons[c["file"]] = (p, c)
    db = R.load_db()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("collections.json", json.dumps(db, ensure_ascii=False, indent=1))
        z.writestr("ikoner/ikoner.json", json.dumps([c for _, c in icons.values()], ensure_ascii=False, indent=1))
        for fn, (p, _) in icons.items():
            z.write(p, "ikoner/" + fn)
    return buf.getvalue(), len(icons), len(db["sets"]), len(db["items"])


def publish(note=""):
    repo, _ = source()
    tok = publisher_token()
    if not repo:
        raise RuntimeError("Programmet ved ikke, hvor det skal dele til (kun den installerede version kan dele).")
    if not tok:
        raise RuntimeError("Der er ingen udgiver-nøgle på denne PC.")
    rel = _release(repo, tok)
    if rel is None:
        rel = json.loads(http("POST", "%s/repos/%s/releases" % (API, repo), tok, {
            "tag_name": TAG, "name": "Fælles rettelser", "prerelease": True,
            "body": "Fælles sets, items og ikoner. Programmet henter dem selv. Rør ikke denne udgivelse."}))
    assets = {a["name"]: a for a in rel.get("assets", [])}
    rev = 0
    if "data.json" in assets:
        try:
            rev = int(json.loads(http("GET", assets["data.json"]["url"], tok, accept="application/octet-stream"))["rev"])
        except Exception:
            rev = 0
    rev += 1
    data, n_icons, n_sets, n_items = build_package()
    zname = "faelles-%d.zip" % rev
    man = {"rev": rev, "zip": zname, "sha256": hashlib.sha256(data).hexdigest(),
           "date": time.strftime("%Y-%m-%d %H:%M"), "note": note,
           "sets": n_sets, "items": n_items, "icons": n_icons}
    up = rel["upload_url"].split("{")[0]
    http("POST", up + "?name=" + zname, tok, data, "application/zip", timeout=120)
    if "data.json" in assets:     # skift manifestet til sidst, så ingen henter en halv pakke
        http("DELETE", assets["data.json"]["url"], tok)
    http("POST", up + "?name=data.json", tok, json.dumps(man).encode(), "application/json")
    for name, a in assets.items():
        if name.startswith("faelles-") and name != zname:
            try:
                http("DELETE", a["url"], tok)
            except Exception:
                pass
    # udgiverens egen fælles-mappe svarer nu til det delte
    try:
        check(force=True)
    except Exception:
        pass
    return man
