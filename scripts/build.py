import argparse
import html
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import yaml

ROOT = Path(__file__).resolve().parent.parent
KST = timezone(timedelta(hours=9))
KEEP_DAYS = 60
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>?#]+", re.I)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def clean(text):
    if not text:
        return ""
    text = TAG_RE.sub(" ", text)
    return WS_RE.sub(" ", html.unescape(text)).strip()


def keyword_patterns(words):
    pats = []
    for w in words:
        parts = [re.escape(p) for p in re.split(r"[\s\-]+", w.strip()) if p]
        if parts:
            pats.append((w, re.compile(r"\b" + r"[\s\-]+".join(parts) + r"s?\b", re.I)))
    return pats


def score(paper, pats):
    hits, pts = [], 0
    for word, pat in pats:
        t = bool(pat.search(paper["title"]))
        a = bool(pat.search(paper["abstract"]))
        if t or a:
            hits.append(word)
            pts += 2 if t else 1
    return pts, hits


def entry_doi(e):
    for key in ("prism_doi", "dc_identifier", "id", "link"):
        val = e.get(key) or ""
        m = DOI_RE.search(val)
        if m:
            return m.group(0).rstrip(".").lower()
    return None


def entry_date(e):
    for key in ("published_parsed", "updated_parsed", "prism_publicationdate"):
        val = e.get(key)
        if hasattr(val, "tm_year"):
            return datetime(*val[:6], tzinfo=timezone.utc).isoformat()
    return None


def split_names(s):
    if ";" in s:
        parts = s.split(";")
    else:
        parts = re.split(r",\s*(?:and\s+)?|\s+and\s+", s)
    return [p.strip() for p in parts if p.strip()]


def entry_authors(e):
    names = [a.get("name", "") for a in e.get("authors", []) if a.get("name")]
    if not names and e.get("author"):
        names = [e["author"]]
    if len(names) == 1:
        names = split_names(names[0])
    return names


def fetch(journal):
    d = feedparser.parse(journal["url"], agent=UA)
    status = getattr(d, "status", 200)
    if status >= 400:
        raise RuntimeError(f"HTTP {status}")
    if d.bozo and not d.entries:
        raise RuntimeError(type(d.bozo_exception).__name__)
    if not d.entries:
        raise RuntimeError("빈 피드")
    papers = []
    for e in d.entries:
        title = clean(e.get("title"))
        link = e.get("link", "")
        if not title or not link:
            continue
        doi = entry_doi(e)
        papers.append({
            "id": doi or link,
            "doi": doi,
            "title": title,
            "link": link,
            "authors": entry_authors(e),
            "abstract": clean(e.get("summary") or e.get("description")),
            "journal": journal["short"],
            "group": journal["group"],
            "published": entry_date(e),
        })
    return papers


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config"))
    ap.add_argument("--out", default=str(ROOT / "docs"))
    args = ap.parse_args()

    cfg = Path(args.config)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    journals = load_yaml(cfg / "journals.yml")["journals"]
    pats = keyword_patterns(load_yaml(cfg / "keywords.yml").get("keywords", []))

    store_path = out / "papers.json"
    store = {}
    if store_path.exists():
        for p in json.loads(store_path.read_text(encoding="utf-8")).get("papers", []):
            store[p["id"]] = p

    now = datetime.now(timezone.utc)
    failed = []
    for j in journals:
        try:
            papers = fetch(j)
        except Exception as exc:
            failed.append({"journal": j["short"], "reason": str(exc)})
            print(f"[실패] {j['short']}: {exc}")
            continue
        print(f"[완료] {j['short']}: {len(papers)}편")
        for p in papers:
            old = store.get(p["id"])
            p["first_seen"] = old["first_seen"] if old else now.isoformat()
            store[p["id"]] = p

    cutoff = now - timedelta(days=KEEP_DAYS)
    papers = []
    for p in store.values():
        if datetime.fromisoformat(p["first_seen"]) < cutoff:
            continue
        p["score"], p["matches"] = score(p, pats)
        papers.append(p)
    papers.sort(key=lambda p: p.get("published") or p["first_seen"], reverse=True)

    updated = now.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")
    payload = {
        "updated": updated,
        "updated_iso": now.isoformat(),
        "groups": list(dict.fromkeys(j["group"] for j in journals)),
        "journals": [{"short": j["short"], "name": j["name"], "group": j["group"]} for j in journals],
        "keywords": [w for w, _ in pats],
        "failed": failed,
        "papers": papers,
    }
    store_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    template = (ROOT / "scripts" / "template.html").read_text(encoding="utf-8")
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    (out / "index.html").write_text(template.replace("__DATA__", data), encoding="utf-8")
    (out / ".nojekyll").touch()
    print(f"논문 {len(papers)}편, 실패 {len(failed)}개 → {out / 'index.html'}")


if __name__ == "__main__":
    main()
