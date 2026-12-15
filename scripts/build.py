import argparse
import html
import json
import os
import re
import shutil
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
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
NEWS_DOI_RE = re.compile(r"^10\.1038/d\d")
VOL_ISS_RE = re.compile(r"Volume\s+(\d+),\s*Issue\s+(\w+)", re.I)
APS_AUTHORS_RAW_RE = re.compile(r"^\s*Author\(s\):.*?(?:<br\s*/?>|</p>)", re.I | re.S)
NATURE_PREFIX_RE = re.compile(r"^[^;]{0,80}Published online:[^;]{0,40};\s*doi:\S+\s*", re.I)
APS_TAIL_RE = re.compile(r"\s*\[(?:Phys\.|Rev\.)[^\]]*\]\s*Published.*$", re.I)
CITE_ONLY_RE = re.compile(
    r"^[^.]{0,80},\s*(?:EarlyView|Ahead of Print|Accepted Article|Early Access|Volume\s+\d+[^.]*)\.?\s*$", re.I
)


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def clean(text):
    if not text:
        return ""
    text = TAG_RE.sub(" ", text)
    return WS_RE.sub(" ", html.unescape(text)).strip()


def tidy_abstract(text, title, authors):
    t = NATURE_PREFIX_RE.sub("", text or "")
    t = APS_TAIL_RE.sub("", t)
    if t.startswith("Author(s):"):
        last = authors[-1] if authors else ""
        i = t.find(last) if last else -1
        t = t[i + len(last):] if i >= 0 else t[len("Author(s):"):]
    t = t.strip()
    if len(t) < 200 and CITE_ONLY_RE.match(t):
        return ""
    if t.rstrip(". ").lower() == title.rstrip(". ").lower():
        return ""
    return t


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


def count_hits(paper, pats):
    text = paper["title"] + " " + paper["abstract"]
    return sum(1 for _, pat in pats if pat.search(text))


def classify(paper, field_pats, kind_pats):
    fields = [name for name, pats in field_pats if count_hits(paper, pats)]
    if paper.get("doi") and NEWS_DOI_RE.match(paper["doi"]):
        return fields, "news"
    t = count_hits(paper, kind_pats["theory"]) + (1 if fields else 0)
    e = count_hits(paper, kind_pats["experiment"])
    kind = "theory" if t > e else "experiment" if e > t else "both" if t else "unknown"
    return fields, kind


def entry_doi(e):
    for key in ("prism_doi", "dc_identifier", "id", "link"):
        val = e.get(key) or ""
        m = DOI_RE.search(val)
        if m:
            return m.group(0).rstrip(".").lower()
    return None


def entry_date(e):
    for key in ("published_parsed", "updated_parsed"):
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


def date_parts_iso(item, key, full_only=False):
    parts = (item.get(key) or {}).get("date-parts")
    if not parts or not parts[0] or not parts[0][0]:
        return None
    if full_only and len(parts[0]) < 3:
        return None
    y, m, d = (parts[0] + [1, 1])[:3]
    return datetime(y, m, d, tzinfo=timezone.utc).isoformat()


def crossref_date(item):
    created = (item.get("created") or {}).get("date-time")
    created = created.replace("Z", "+00:00") if created else None
    candidates = (
        date_parts_iso(item, "published-online", full_only=True),
        created,
        date_parts_iso(item, "published-print", full_only=True),
        date_parts_iso(item, "published"),
    )
    limit = datetime.now(timezone.utc) + timedelta(days=1)
    for iso in candidates:
        if iso and datetime.fromisoformat(iso) <= limit:
            return iso
    return created


def crossref_query(issn, date_filter, since):
    params = {
        "filter": f"{date_filter}:{since}",
        "sort": "published",
        "order": "desc",
        "rows": 1000,
        "select": "DOI,title,author,abstract,published-online,published-print,published,created,type,volume,issue",
    }
    mailto = os.environ.get("CROSSREF_MAILTO")
    if mailto:
        params["mailto"] = mailto
    url = f"https://api.crossref.org/journals/{issn}/works?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "journal-digest (GitHub Actions)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["message"]["items"]


def fetch_crossref(journal, days=21):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    items = {}
    for f in ("from-online-pub-date", "from-print-pub-date"):
        for it in crossref_query(journal["crossref"], f, since):
            items[(it.get("DOI") or "").lower()] = it
    papers = []
    for doi, it in items.items():
        title = clean((it.get("title") or [""])[0])
        if not title or not doi or it.get("type") not in (None, "journal-article"):
            continue
        authors = [" ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name", "")
                   for a in it.get("author", [])]
        authors = [a for a in authors if a]
        papers.append({
            "id": doi,
            "doi": doi,
            "title": title,
            "link": f"https://doi.org/{doi}",
            "authors": authors,
            "abstract": tidy_abstract(clean(it.get("abstract")), title, authors),
            "journal": journal["short"],
            "group": journal["group"],
            "published": crossref_date(it),
            "volume": it.get("volume"),
            "issue": it.get("issue"),
            "issue_date": date_parts_iso(it, "published-print", full_only=True),
        })
    if not papers:
        raise RuntimeError("빈 결과")
    return papers


def fetch_rss(journal):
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
        raw = e.get("summary") or e.get("description") or ""
        vol, iss = e.get("prism_volume"), e.get("prism_number")
        m = VOL_ISS_RE.search(clean(raw))
        if m and not (vol and iss):
            vol, iss = m.group(1), m.group(2)
        authors = entry_authors(e)
        doi = entry_doi(e)
        papers.append({
            "id": doi or link,
            "doi": doi,
            "title": title,
            "link": link,
            "authors": authors,
            "abstract": tidy_abstract(clean(APS_AUTHORS_RAW_RE.sub("", raw)), title, authors),
            "journal": journal["short"],
            "group": journal["group"],
            "published": entry_date(e),
            "volume": vol,
            "issue": iss,
            "issue_date": None,
        })
    return papers


def fetch(journal):
    merged, errors = {}, []
    if journal.get("url"):
        try:
            for p in fetch_rss(journal):
                merged[p["id"]] = p
        except Exception as exc:
            errors.append(f"RSS {exc}")
    if journal.get("crossref"):
        try:
            for c in fetch_crossref(journal):
                p = merged.get(c["id"])
                if p is None:
                    merged[c["id"]] = c
                    continue
                for key in ("volume", "issue", "issue_date", "published"):
                    if not p.get(key) and c.get(key):
                        p[key] = c[key]
                if len(c["abstract"]) > len(p["abstract"]):
                    p["abstract"] = c["abstract"]
                if not p["authors"]:
                    p["authors"] = c["authors"]
        except Exception as exc:
            errors.append(f"Crossref {exc}")
    if not merged:
        raise RuntimeError(", ".join(errors) or "설정 없음")
    for e in errors:
        print(f"  [일부 실패] {journal['short']}: {e}")
    return list(merged.values())


def kst_day(iso):
    return datetime.fromisoformat(iso).astimezone(KST).strftime("%Y-%m-%d")


def collect_issues(papers):
    groups = defaultdict(list)
    for p in papers:
        if p.get("volume") and p.get("issue"):
            groups[(p["journal"], str(p["volume"]), str(p["issue"]))].append(p)
    issues = []
    for (j, v, i), ps in groups.items():
        dates = [p["issue_date"] for p in ps if p.get("issue_date")]
        if not dates:
            dates = [p.get("published") or p["first_seen"] for p in ps]
        day = Counter(kst_day(d) for d in dates).most_common(1)[0][0]
        issues.append({"journal": j, "volume": v, "issue": i, "date": day, "count": len(ps)})
    issues.sort(key=lambda x: x["date"], reverse=True)
    return issues


SHARDS = 64
LITE_KEYS = ("id", "title", "link", "journal", "group", "published", "first_seen",
             "volume", "issue", "score", "matches", "fields", "kind")


def shard_of(s):
    h = 0x811C9DC5
    for ch in s:
        h ^= ord(ch)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h % SHARDS


def write_abstracts(papers, out):
    shards = [dict() for _ in range(SHARDS)]
    for p in papers:
        if p["abstract"]:
            shards[shard_of(p["id"])][p["id"]] = p["abstract"]
    d = out / "abs"
    d.mkdir(exist_ok=True)
    for i, s in enumerate(shards):
        (d / f"{i:02d}.json").write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def lite(p):
    q = {k: p.get(k) for k in LITE_KEYS}
    q["authors"] = p.get("authors", [])[:4]
    q["nauth"] = len(p.get("authors", []))
    q["hasabs"] = bool(p["abstract"])
    return q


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
    fcfg = load_yaml(cfg / "fields.yml") if (cfg / "fields.yml").exists() else {}
    field_pats = [(f["name"], keyword_patterns(f.get("keywords", []))) for f in fcfg.get("fields", [])]
    kcfg = fcfg.get("kind", {})
    kind_pats = {k: keyword_patterns(kcfg.get(k, [])) for k in ("theory", "experiment")}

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
    by_short = {j["short"]: j for j in journals}
    papers = []
    for p in store.values():
        if datetime.fromisoformat(p["first_seen"]) < cutoff:
            continue
        j = by_short.get(p["journal"])
        if j is None:
            continue
        if not j.get("url") and not p["link"].startswith("https://doi.org/"):
            continue
        if not p.get("volume"):
            m = VOL_ISS_RE.search(p.get("abstract", ""))
            if m:
                p["volume"], p["issue"] = m.group(1), m.group(2)
        p["abstract"] = tidy_abstract(p.get("abstract", ""), p["title"], p.get("authors", []))
        p["score"], p["matches"] = score(p, pats)
        p["fields"], p["kind"] = classify(p, field_pats, kind_pats)
        papers.append(p)
    papers.sort(key=lambda p: p.get("published") or p["first_seen"], reverse=True)

    updated = now.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")
    payload = {
        "updated": updated,
        "updated_iso": now.isoformat(),
        "groups": list(dict.fromkeys(j["group"] for j in journals)),
        "journals": [{"short": j["short"], "name": j["name"], "group": j["group"]} for j in journals],
        "keywords": [w for w, _ in pats],
        "fields": [name for name, _ in field_pats],
        "issues": collect_issues(papers),
        "failed": failed,
        "papers": papers,
    }
    store_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    write_abstracts(papers, out)
    page = dict(payload, papers=[lite(p) for p in papers], shards=SHARDS)
    template = (ROOT / "scripts" / "template.html").read_text(encoding="utf-8")
    data = json.dumps(page, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    (out / "index.html").write_text(template.replace("__DATA__", data), encoding="utf-8")
    for name in ("favicon.svg", "favicon.png"):
        src = ROOT / "scripts" / name
        if src.exists():
            shutil.copy(src, out / name)
    (out / ".nojekyll").touch()
    print(f"논문 {len(papers)}편, 이슈 {len(payload['issues'])}개, 실패 {len(failed)}개 → {out / 'index.html'}")


if __name__ == "__main__":
    main()
