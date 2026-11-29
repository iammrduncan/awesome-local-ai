#!/usr/bin/env python3
"""Build, check, refresh and search the awesome-local-ai list.

The YAML under data/ is the source of truth (see data/SCHEMA.md). This script:

  refresh   fetch GitHub stars, Hugging Face likes, arXiv metadata and citation counts
            into data/stats.json
  build     render README.md, papers/README.md and papers/learning.md, sorted by those numbers
  check     validate the YAML and report renamed, archived, stale or missing entries
  find      list candidate repos and papers that are not on the list yet
  lookup    show the numbers for a repo or arXiv id and whether it is listed

Needs Python 3.9+ and PyYAML. GitHub calls use $GITHUB_TOKEN, $GH_TOKEN or `gh auth token`.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - environment problem, not a code path
    sys.exit("PyYAML is required: pip install pyyaml")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
STATS_PATH = DATA / "stats.json"
REJECTED_PATH = DATA / "rejected.yml"
USER_AGENT = "awesome-list-stats/1.0"
REPO_URL = "https://github.com/iammrduncan/awesome-local-ai"

PAGES = {
    "list": {"dir": DATA / "list", "out": ROOT / "README.md", "kind": "list"},
    "papers": {"dir": DATA / "papers", "out": ROOT / "papers" / "README.md", "kind": "paper"},
    "learning": {"dir": DATA / "learning", "out": ROOT / "papers" / "learning.md", "kind": "learning"},
}

HARDWARE = {
    "nvidia": "NVIDIA",
    "amd": "AMD",
    "intel": "Intel",
    "apple": "Apple",
    "cpu": "CPU",
    "vulkan": "Vulkan",
    "mobile": "Mobile",
    "browser": "Browser",
    "npu": "NPU",
    "tpu": "TPU",
}
LEARNING_KINDS = {"book", "course", "blog", "lecture", "video", "repo", "docs"}
LIST_FIELDS = {"name", "repo", "url", "hf", "description", "strengths", "hardware", "closed", "note"}
LEARNING_FIELDS = LIST_FIELDS | {"kind", "author"}
PAPER_FIELDS = {"title", "arxiv", "note", "code", "year"}
CATEGORY_FIELDS = {"id", "title", "description", "intro", "layout", "items", "sections"}
SECTION_FIELDS = {"title", "description", "items"}
HYPE = re.compile(
    r"\b(blazing(ly)?|powerful|revolutionary|seamless(ly)?|cutting[- ]edge|state[- ]of[- ]the[- ]art|"
    r"game[- ]chang\w*|effortless(ly)?|lightning[- ]fast|world[- ]class|best[- ]in[- ]class|next[- ]gen\w*|"
    r"supercharg\w*|unleash\w*|ultimate)\b",
    re.I,
)
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
ARXIV_RE = re.compile(r"^(\d{4}\.\d{4,5}|[a-z-]+(\.[A-Z]{2})?/\d{7})$")
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FILE_RE = re.compile(r"^\d{2}-[a-z0-9-]+\.yml$")
STALE_DAYS = 548  # 18 months


# --------------------------------------------------------------------------- data loading


def load_page(page: str) -> list[dict]:
    cats = []
    for path in sorted(PAGES[page]["dir"].glob("*.yml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(doc, dict):
            raise SystemExit(f"{rel(path)}: top level must be a mapping")
        doc["_path"] = path
        cats.append(doc)
    return cats


def sections_of(cat: dict):
    """Yield (section or None, items) for a category."""
    if cat.get("sections"):
        for sec in cat["sections"] or []:
            yield sec, (sec.get("items") or [])
    else:
        yield None, (cat.get("items") or [])


def iter_items(page: str):
    for cat in load_page(page):
        for sec, items in sections_of(cat):
            for item in items:
                yield cat, sec, item


def load_stats() -> dict:
    if STATS_PATH.exists():
        stats = json.loads(STATS_PATH.read_text(encoding="utf-8"))
    else:
        stats = {}
    for key in ("github", "hf", "arxiv"):
        stats.setdefault(key, {})
    return stats


def save_stats(stats: dict) -> None:
    STATS_PATH.write_text(json.dumps(stats, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def load_rejected() -> dict:
    if not REJECTED_PATH.exists():
        return {"repos": [], "papers": []}
    doc = yaml.safe_load(REJECTED_PATH.read_text(encoding="utf-8")) or {}
    return {"repos": doc.get("repos") or [], "papers": doc.get("papers") or []}


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def norm_repo(value: str) -> str:
    value = value.strip()
    value = re.sub(r"^(https?://)?(www\.)?github\.com/", "", value)
    value = re.sub(r"(\.git)?/*$", "", value)
    return "/".join(value.split("/")[:2])


def norm_arxiv(value: str) -> str:
    value = str(value).strip()
    value = re.sub(r"^(https?://)?(www\.)?(arxiv\.org|huggingface\.co/papers)/(abs|pdf|html)?/?", "", value)
    value = re.sub(r"^arxiv:", "", value, flags=re.I)
    value = re.sub(r"(\.pdf)?$", "", value)
    return re.sub(r"v\d+$", "", value)


def listed_index() -> dict:
    """Map lower-cased repo names and arXiv ids to where they are listed."""
    index: dict[str, list[str]] = {}
    stats = load_stats()
    for page in PAGES:
        for cat, sec, item in iter_items(page):
            where = f"{rel(cat['_path'])} > {(sec or {}).get('title') or cat.get('title')}"
            for repo in (item.get("repo"), item.get("code")):
                if repo:
                    index.setdefault(repo.lower(), []).append(where)
                    canon = (stats["github"].get(repo.lower()) or {}).get("canonical")
                    if canon:
                        index.setdefault(canon.lower(), []).append(where)
            if item.get("arxiv"):
                index.setdefault(str(item["arxiv"]), []).append(where)
    return index


# --------------------------------------------------------------------------- HTTP


def http(url: str, *, data=None, headers=None, timeout: int = 40, retries: int = 4):
    """Return (status, body bytes). Retries 429 and 5xx with exponential backoff."""
    hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        hdrs.setdefault("Content-Type", "application/json")
    delay = 3.0
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=body, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as err:
            if err.code in (429, 500, 502, 503, 504) and attempt < retries:
                wait = err.headers.get("Retry-After")
                time.sleep(float(wait) if wait and wait.isdigit() else delay)
                delay *= 2
                continue
            return err.code, err.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
            if attempt < retries:
                time.sleep(delay)
                delay *= 2
                continue
            return 0, str(err).encode()
    return 0, b"retries exhausted"


def github_token() -> str | None:
    for key in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(key):
            return os.environ[key]
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True, timeout=20)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def gh_headers() -> dict:
    token = github_token()
    if not token:
        raise SystemExit("No GitHub token: set GITHUB_TOKEN or run `gh auth login`.")
    return {"Authorization": f"bearer {token}", "Accept": "application/vnd.github+json"}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# --------------------------------------------------------------------------- fetchers


def fetch_github(repos: list[str]) -> dict[str, dict]:
    """Stars and status for owner/name strings. Follows renames and transfers."""
    headers = gh_headers()
    out: dict[str, dict] = {}
    fields = "nameWithOwner stargazerCount isArchived isFork pushedAt description"
    for start in range(0, len(repos), 60):
        chunk = repos[start : start + 60]
        parts = []
        for i, repo in enumerate(chunk):
            owner, name = repo.split("/", 1)
            parts.append(f"r{i}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{ {fields} }}")
        status, body = http(
            "https://api.github.com/graphql", data={"query": "query {\n" + "\n".join(parts) + "\n}"}, headers=headers
        )
        if status != 200:
            raise SystemExit(f"GitHub GraphQL returned {status}: {body[:300]!r}")
        payload = json.loads(body).get("data") or {}
        for i, repo in enumerate(chunk):
            node = payload.get(f"r{i}")
            if node:
                out[repo] = {
                    "canonical": node["nameWithOwner"],
                    "stars": node["stargazerCount"],
                    "archived": node["isArchived"],
                    "fork": node["isFork"],
                    "pushed_at": node["pushedAt"],
                    "description": node["description"],
                }
        print(f"  github: {min(start + 60, len(repos))}/{len(repos)}", file=sys.stderr)
    # GraphQL does not follow every rename; REST does (urllib follows the 301).
    for repo in [r for r in repos if r not in out]:
        status, body = http(f"https://api.github.com/repos/{repo}", headers=headers)
        if status == 200:
            node = json.loads(body)
            out[repo] = {
                "canonical": node["full_name"],
                "stars": node["stargazers_count"],
                "archived": node["archived"],
                "fork": node["fork"],
                "pushed_at": node["pushed_at"],
                "description": node["description"],
            }
        elif status == 404:
            out[repo] = {"missing": True}
        else:
            print(f"  github: {repo} returned {status}; keeping old numbers", file=sys.stderr)
    return out


def fetch_hf(ids: list[str]) -> dict[str, dict]:
    def one(hf_id: str):
        if hf_id.startswith(("spaces/", "datasets/")):
            kind, rest = hf_id.split("/", 1)
            url = f"https://huggingface.co/api/{kind}/{rest}"
        else:
            url = f"https://huggingface.co/api/models/{hf_id}"
        status, body = http(url)
        if status == 200:
            return hf_id, {"likes": json.loads(body).get("likes", 0)}
        if status in (401, 404):
            return hf_id, {"missing": True}
        return hf_id, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        return {k: v for k, v in pool.map(one, ids) if v is not None}


ATOM = {"a": "http://www.w3.org/2005/Atom"}


def parse_arxiv_feed(body: bytes) -> list[dict]:
    root = ET.fromstring(body)
    entries = []
    for entry in root.findall("a:entry", ATOM):
        raw_id = entry.findtext("a:id", default="", namespaces=ATOM)
        if "/abs/" not in raw_id:
            continue  # arXiv reports bad ids as an entry without /abs/
        entries.append(
            {
                "id": re.sub(r"v\d+$", "", raw_id.split("/abs/", 1)[1]),
                "title": " ".join(entry.findtext("a:title", default="", namespaces=ATOM).split()),
                "published": entry.findtext("a:published", default="", namespaces=ATOM)[:10],
                "authors": [a.findtext("a:name", default="", namespaces=ATOM) for a in entry.findall("a:author", ATOM)],
            }
        )
    return entries


def fetch_arxiv_meta(ids: list[str]) -> dict[str, dict]:
    out = {}
    for start in range(0, len(ids), 100):
        chunk = ids[start : start + 100]
        query = urllib.parse.urlencode({"id_list": ",".join(chunk), "max_results": len(chunk)})
        status, body = http(f"https://export.arxiv.org/api/query?{query}", timeout=90)
        if status != 200:
            print(f"  arxiv: batch at {start} returned {status}; keeping old metadata", file=sys.stderr)
            continue
        for entry in parse_arxiv_feed(body):
            out[entry["id"]] = {
                "title": entry["title"],
                "published": entry["published"],
                "year": int(entry["published"][:4]) if entry["published"] else None,
                "authors": entry["authors"][:3] + (["et al."] if len(entry["authors"]) > 3 else []),
            }
        for aid in chunk:
            out.setdefault(aid, {"missing": True})
        print(f"  arxiv: {min(start + 100, len(ids))}/{len(ids)}", file=sys.stderr)
        time.sleep(3)  # arXiv asks for one request every three seconds
    return out


def fetch_citations(ids: list[str]) -> dict[str, tuple[int, str]]:
    """Citation counts: Semantic Scholar first (merges versions), OpenAlex for the rest."""
    out: dict[str, tuple[int, str]] = {}
    headers = {"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else {}
    for start in range(0, len(ids), 400):
        chunk = ids[start : start + 400]
        status, body = http(
            "https://api.semanticscholar.org/graph/v1/paper/batch?fields=citationCount",
            data={"ids": [f"ARXIV:{aid}" for aid in chunk]},
            headers=headers,
            retries=5,
        )
        if status == 200:
            for aid, rec in zip(chunk, json.loads(body)):
                if rec and rec.get("citationCount") is not None:
                    out[aid] = (rec["citationCount"], "semanticscholar")
        else:
            print(f"  semanticscholar: returned {status}; falling back to OpenAlex", file=sys.stderr)
        time.sleep(1.5)

    def openalex(aid: str):
        url = f"https://api.openalex.org/works/doi:10.48550/arXiv.{aid}?select=cited_by_count"
        status, body = http(url)
        if status == 200:
            return aid, (json.loads(body).get("cited_by_count", 0), "openalex")
        return aid, None

    rest = [aid for aid in ids if aid not in out]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for aid, value in pool.map(openalex, rest):
            if value:
                out[aid] = value
    return out


def fetch_hf_upvotes(ids: list[str]) -> dict[str, int]:
    def one(aid: str):
        status, body = http(f"https://huggingface.co/api/papers/{aid}", retries=2)
        if status == 200:
            return aid, json.loads(body).get("upvotes", 0)
        if status == 404:
            return aid, 0
        return aid, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        return {aid: n for aid, n in pool.map(one, ids) if n is not None}


# --------------------------------------------------------------------------- refresh


def cmd_refresh(args) -> int:
    stats = load_stats()
    repos, hf_ids, arxiv_ids = set(), set(), set()
    for page in PAGES:
        for _, _, item in iter_items(page):
            for key in ("repo", "code"):
                if item.get(key) and REPO_RE.match(str(item[key])):
                    repos.add(item[key])
            if item.get("hf"):
                hf_ids.add(item["hf"])
            if item.get("arxiv") and ARXIV_RE.match(str(item["arxiv"])):
                arxiv_ids.add(str(item["arxiv"]))

    want = set(args.only or ["github", "hf", "papers"])
    stamp = now_iso()

    def todo(ids, bucket, done_key):
        ids = sorted(ids, key=str.lower)
        if args.missing_only:
            ids = [i for i in ids if done_key not in stats[bucket].get(i.lower() if bucket == "github" else i, {})]
        return ids

    if "github" in want:
        targets = todo(repos, "github", "stars")
        print(f"GitHub: {len(targets)} repos", file=sys.stderr)
        for repo, rec in fetch_github(targets).items():
            stats["github"][repo.lower()] = {**rec, "fetched": stamp}
    if "hf" in want and hf_ids:
        targets = todo(hf_ids, "hf", "likes")
        print(f"Hugging Face: {len(targets)} ids", file=sys.stderr)
        for hf_id, rec in fetch_hf(targets).items():
            stats["hf"][hf_id] = {**rec, "fetched": stamp}
    if "papers" in want and arxiv_ids:
        targets = todo(arxiv_ids, "arxiv", "citations")
        print(f"Papers: {len(targets)} arXiv ids", file=sys.stderr)
        meta = fetch_arxiv_meta(targets)
        cites = fetch_citations(targets)
        upvotes = fetch_hf_upvotes(targets)
        for aid in targets:
            rec = dict(stats["arxiv"].get(aid, {}))
            if aid in meta:
                rec.pop("missing", None)
                rec.update(meta[aid])
            if aid in cites:
                rec["citations"], rec["citations_source"] = cites[aid]
            if aid in upvotes:
                rec["hf_upvotes"] = upvotes[aid]
            rec["fetched"] = stamp
            stats["arxiv"][aid] = rec

    # Drop numbers for entries no longer on any page so stats.json does not grow forever.
    live_repos = {r.lower() for r in repos}
    stats["github"] = {k: v for k, v in stats["github"].items() if k in live_repos}
    stats["hf"] = {k: v for k, v in stats["hf"].items() if k in hf_ids}
    stats["arxiv"] = {k: v for k, v in stats["arxiv"].items() if k in arxiv_ids}
    if not args.missing_only and not args.only:
        stats["updated"] = stamp  # the date the pages show: only a full refresh moves it
    save_stats(stats)
    print(
        f"Wrote {rel(STATS_PATH)}: {len(stats['github'])} repos, {len(stats['hf'])} HF ids, "
        f"{len(stats['arxiv'])} papers",
        file=sys.stderr,
    )
    return 0


# --------------------------------------------------------------------------- rendering


class Slugger:
    """GitHub's heading anchors: lower-case, punctuation dropped, spaces to hyphens, -N for repeats."""

    def __init__(self):
        self.seen: dict[str, int] = {}

    def __call__(self, text: str) -> str:
        slug = re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")
        if slug in self.seen:
            self.seen[slug] += 1
            return f"{slug}-{self.seen[slug]}"
        self.seen[slug] = 0
        return slug


def fmt_num(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    if n >= 1000:
        return f"{n / 1000:.1f}".rstrip("0").rstrip(".") + "k"
    return str(n)


def sentence(text: str) -> str:
    text = " ".join(str(text).split())
    return text if not text or text[-1] in ".!?)" else text + "."


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def gh_stat(stats: dict, repo: str | None) -> dict | None:
    if not repo:
        return None
    rec = stats["github"].get(repo.lower())
    return rec if rec and not rec.get("missing") else None


def item_sort_key(item: dict, stats: dict):
    name = str(item.get("name") or item.get("title") or "").lower()
    rec = gh_stat(stats, item.get("repo"))
    if rec:
        return (0, -rec["stars"], name)
    hf = stats["hf"].get(item.get("hf") or "")
    if hf and not hf.get("missing"):
        return (1, -hf["likes"], name)
    return (2, 0, name)


def paper_sort_key(item: dict, stats: dict):
    rec = stats["arxiv"].get(str(item.get("arxiv")), {})
    year = item.get("year") or rec.get("year") or 0
    if rec.get("citations") is not None:
        return (0, -rec["citations"], -rec.get("hf_upvotes", 0), -year)
    return (1, -rec.get("hf_upvotes", 0), -year, str(item.get("title", "")).lower())


def metric_badge(item: dict, stats: dict) -> str:
    rec = gh_stat(stats, item.get("repo"))
    if rec:
        return f"⭐ {fmt_num(rec['stars'])}"
    hf = stats["hf"].get(item.get("hf") or "")
    if hf and not hf.get("missing"):
        return f"❤️ {fmt_num(hf['likes'])}"
    return ""


def item_url(item: dict) -> str:
    return item.get("url") or f"https://github.com/{item['repo']}"


def chips(item: dict, stats: dict) -> list[str]:
    out = []
    if item.get("closed"):
        out.append("`closed source`")
    rec = gh_stat(stats, item.get("repo"))
    if rec and rec.get("archived"):
        out.append("`archived`")
    return out


def hardware_text(item: dict) -> str:
    return ", ".join(HARDWARE.get(h, str(h)) for h in item.get("hardware") or [])


def render_list_item(item: dict, stats: dict) -> str:
    head = [f"[{item['name']}]({item_url(item)})"]
    badge = metric_badge(item, stats)
    if badge:
        head.append(badge)
    head += chips(item, stats)
    if item.get("kind"):
        head.append(f"`{item['kind']}`")
    line = "- " + " ".join(head) + " - " + sentence(item.get("description", ""))
    if item.get("author"):
        line += f" By {sentence(item['author'])}"
    if item.get("strengths"):
        line += f" **Strengths:** {sentence(item['strengths'])}"
    if item.get("hardware"):
        line += f" *Runs on:* {hardware_text(item)}."
    if item.get("note"):
        line += f" *{sentence(item['note'])}*"
    return line


def render_table(items: list[dict], stats: dict) -> list[str]:
    lines = ["| Project | Stars | What it is | Strengths | Runs on |", "| --- | --- | --- | --- | --- |"]
    for item in items:
        desc = sentence(item.get("description", ""))
        extra = " ".join(chips(item, stats))
        if item.get("note"):
            desc += f" *{sentence(item['note'])}*"
        name = f"[{item['name']}]({item_url(item)})" + (f" {extra}" if extra else "")
        lines.append(
            "| "
            + " | ".join(
                cell(x)
                for x in (
                    name,
                    metric_badge(item, stats) or "—",
                    desc,
                    sentence(item["strengths"]) if item.get("strengths") else "",
                    hardware_text(item),
                )
            )
            + " |"
        )
    return lines


def render_paper(item: dict, stats: dict) -> str:
    aid = str(item["arxiv"])
    rec = stats["arxiv"].get(aid, {})
    year = item.get("year") or rec.get("year")
    head = f"- [{' '.join(str(item['title']).split())}](https://arxiv.org/abs/{aid})"
    meta = []
    if year:
        meta.append(str(year))
    if rec.get("citations") is not None:
        meta.append(f"📑 {fmt_num(rec['citations'])}")
    if rec.get("hf_upvotes"):
        meta.append(f"🤗 {fmt_num(rec['hf_upvotes'])}")
    line = head + (f" ({' · '.join(meta)})" if meta else "") + " - " + sentence(item.get("note", ""))
    if item.get("code"):
        code = gh_stat(stats, item["code"])
        line += f" [Code](https://github.com/{item['code']})" + (f" ⭐ {fmt_num(code['stars'])}" if code else "")
    return line


def sorted_items(items: list[dict], kind: str, stats: dict) -> list[dict]:
    key = paper_sort_key if kind == "paper" else item_sort_key
    return sorted(items, key=lambda it: key(it, stats))


def count_items(cats: list[dict]) -> int:
    return sum(len(items) for cat in cats for _, items in sections_of(cat))


def render_body(cats: list[dict], kind: str, stats: dict, slug: Slugger, toc_extra: list[str]) -> list[str]:
    """Contents list plus every category. Headings are slugged in document order."""
    slug("Contents")
    plan = []
    for cat in cats:
        cat_slug = slug(cat["title"])
        sec_slugs = [slug(sec["title"]) for sec, _ in sections_of(cat) if sec]
        plan.append((cat, cat_slug, sec_slugs))
    extra_slugs = [(title, slug(title)) for title in toc_extra]

    out = ["## Contents", ""]
    for cat, cat_slug, sec_slugs in plan:
        out.append(f"- [{cat['title']}](#{cat_slug})")
        secs = [sec for sec, _ in sections_of(cat) if sec]
        for sec, sec_slug in zip(secs, sec_slugs):
            out.append(f"  - [{sec['title']}](#{sec_slug})")
    for title, s in extra_slugs:
        out.append(f"- [{title}](#{s})")
    out.append("")

    for cat, _, _ in plan:
        out += [f"## {cat['title']}", ""]
        if cat.get("description"):
            out += [" ".join(str(cat["description"]).split()), ""]
        if cat.get("intro"):
            out += [str(cat["intro"]).rstrip(), ""]
        for sec, items in sections_of(cat):
            if sec:
                out += [f"### {sec['title']}", ""]
                if sec.get("description"):
                    out += [" ".join(str(sec["description"]).split()), ""]
            ordered = sorted_items(items, kind, stats)
            if kind == "paper":
                out += [render_paper(it, stats) for it in ordered]
            elif cat.get("layout") == "table":
                out += render_table(ordered, stats)
            else:
                out += [render_list_item(it, stats) for it in ordered]
            out.append("")
        out += ["**[⬆ back to top](#contents)**", ""]
    return out


GENERATED = "<!-- Generated by scripts/awesome.py from data/. Edit the YAML files, not this file. -->"


def updated_date(stats: dict) -> str:
    return (stats.get("updated") or "never")[:10]


START_HERE = [
    ("runners", "Get a model answering on your machine with a runner or desktop app."),
    ("hardware", "Work out what fits in your memory before you download anything big."),
    ("models", "Pick an open-weight model family and a quantized build of it."),
    ("inference-engines", "When you outgrow the runner, compare engines: the table says what each is best at."),
    ("recipes", "Follow a recipe for your model or your hardware."),
    ("agent-harnesses", "Point a coding agent or harness at your local server."),
]


def category_anchors(cats: list[dict], first_headings: list[str]) -> dict[str, str]:
    """Anchor for each category id, slugged in the same order build() emits headings."""
    slug = Slugger()
    for heading in first_headings:
        slug(heading)
    anchors = {}
    for cat in cats:
        anchors[cat.get("id")] = slug(cat["title"])
        for sec, _ in sections_of(cat):
            if sec:
                slug(sec["title"])
    return anchors


def render_readme(stats: dict) -> str:
    cats = load_page("list")
    n_list = count_items(cats)
    n_papers = count_items(load_page("papers"))
    n_learning = count_items(load_page("learning"))
    anchors = category_anchors(cats, ["Awesome Local AI", "Where to start", "Contents"])
    titles = {cat.get("id"): cat["title"] for cat in cats}
    start = [
        f"{i}. **[{titles[cid]}](#{anchors[cid]})**: {text}"
        for i, (cid, text) in enumerate([s for s in START_HERE if s[0] in titles], 1)
    ]
    slug = Slugger()
    slug("Awesome Local AI")
    if start:
        slug("Where to start")
    footer = ["Papers & Learning", "Contributing", "License"]
    out = [
        GENERATED,
        "",
        "# Awesome Local AI [![Awesome](https://awesome.re/badge.svg)](https://awesome.re)",
        "",
        "> A curated list for running AI on your own hardware: inference engines and what each is best at, "
        "recipes for specific models and machines, the tools and harnesses around them, and the research behind it.",
        "",
        f"**{n_list}** projects and guides · **{n_papers}** [papers](papers/README.md) · "
        f"**{n_learning}** [learning resources](papers/learning.md) · numbers refreshed **{updated_date(stats)}**",
        "",
        "Each section is ordered by GitHub stars (⭐), then Hugging Face likes (❤️); links with neither come last, "
        "alphabetically. Stars measure attention, not quality: read the strengths before you pick. "
        "`closed source` marks software you cannot inspect; `archived` marks an upstream that no longer takes changes.",
        "",
    ]
    if start:
        out += ["## Where to start", ""] + start + [
            f"{len(start) + 1}. **[Papers](papers/README.md)** and **[learning resources](papers/learning.md)**: "
            "learn why the fast paths are fast.",
            "",
        ]
    out += render_body(cats, "list", stats, slug, footer)
    out += [
        "## Papers & Learning",
        "",
        f"- [Papers](papers/README.md) - {n_papers} arXiv papers on architectures, looped and recursive models, "
        "small models, serving, attention and KV cache, speculative decoding, quantization and benchmarking, "
        "ordered by citations.",
        f"- [Learning resources](papers/learning.md) - {n_learning} books, courses, lectures and write-ups "
        "for learning how models and inference engines work.",
        "",
        "## Contributing",
        "",
        "Entries live in [`data/`](data/) as YAML; this README is generated. Read [CONTRIBUTING.md](CONTRIBUTING.md), "
        "edit the YAML, then run `python3 scripts/awesome.py check && python3 scripts/awesome.py build`. "
        "Coding agents can use the [`awesome-curator`](.agents/skills/awesome-curator/SKILL.md) skill to find, "
        "vet and add entries.",
        "",
        "## License",
        "",
        "[Apache License 2.0](LICENSE).",
        "",
    ]
    return "\n".join(out)


def render_subpage(page: str, title: str, blurb: list[str], stats: dict) -> str:
    cats = load_page(page)
    slug = Slugger()
    slug(title)
    out = [GENERATED, "", f"# {title}", ""] + blurb + [""]
    out += render_body(cats, PAGES[page]["kind"], stats, slug, [])
    return "\n".join(out).rstrip() + "\n"


def render_all(stats: dict) -> dict[Path, str]:
    n_papers = count_items(load_page("papers"))
    n_learning = count_items(load_page("learning"))
    papers_blurb = [
        "> arXiv papers behind running models locally and efficiently: architectures, looped and recursive models, "
        "small models and distillation, serving, attention and KV cache, speculative decoding, quantization, "
        "and how to benchmark all of it.",
        "",
        f"[⬅ Back to the list](../README.md) · [Learning resources](learning.md) · **{n_papers}** papers · "
        f"numbers refreshed **{updated_date(stats)}**",
        "",
        "Each section is ordered by citation count (📑, from Semantic Scholar, or OpenAlex when Semantic Scholar has "
        "no record), then Hugging Face paper upvotes (🤗). Citations favour older papers; recent work sits lower "
        "until the field catches up with it.",
    ]
    learning_blurb = [
        "> Books, courses, lectures, handbooks and write-ups for learning how models and inference engines work.",
        "",
        f"[⬅ Back to the list](../README.md) · [Papers](README.md) · **{n_learning}** resources · "
        f"numbers refreshed **{updated_date(stats)}**",
        "",
        "Each section is ordered by GitHub stars (⭐) where the resource lives on GitHub; the rest follow alphabetically.",
    ]
    return {
        PAGES["list"]["out"]: render_readme(stats).rstrip() + "\n",
        PAGES["papers"]["out"]: render_subpage("papers", "Papers", papers_blurb, stats),
        PAGES["learning"]["out"]: render_subpage("learning", "Learning Resources", learning_blurb, stats),
    }


def cmd_build(args) -> int:
    stats = load_stats()
    outputs = render_all(stats)
    if args.check:
        stale = [p for p, text in outputs.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        for path in stale:
            print(f"{rel(path)} is out of date: run python3 scripts/awesome.py build", file=sys.stderr)
        return 1 if stale else 0
    for path, text in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {rel(path)}", file=sys.stderr)
    return 0


# --------------------------------------------------------------------------- check


class Report:
    def __init__(self):
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, where: str, msg: str):
        self.errors.append(f"ERROR   {where}: {msg}")

    def warn(self, where: str, msg: str):
        self.warnings.append(f"warning {where}: {msg}")


def check_text(rep: Report, where: str, field: str, value, max_words: int = 25):
    if not isinstance(value, str) or not value.strip():
        rep.error(where, f"`{field}` must be a non-empty string")
        return
    text = " ".join(value.split())
    if text[-1] not in ".!?)":
        rep.error(where, f"`{field}` must end with a period")
    words = len(text.split())
    if words > max_words:
        rep.warn(where, f"`{field}` has {words} words (aim for {max_words} or fewer)")
    hype = HYPE.search(text)
    if hype:
        rep.warn(where, f"`{field}` uses hype word {hype.group(0)!r}")


def check_url(rep: Report, where: str, value):
    if not isinstance(value, str) or not re.match(r"^https?://[^\s]+$", value):
        rep.error(where, f"bad url {value!r}")
    elif re.search(r"[?&](utm_[a-z]+|ref|source)=", value):
        rep.warn(where, f"url carries a tracking parameter: {value}")


def check_list_item(rep: Report, where: str, item: dict, kind: str, stats: dict):
    allowed = LEARNING_FIELDS if kind == "learning" else LIST_FIELDS
    for key in item:
        if key not in allowed:
            rep.error(where, f"unknown field `{key}`")
    if not isinstance(item.get("name"), str) or not item["name"].strip():
        rep.error(where, "missing `name`")
    if not item.get("repo") and not item.get("url"):
        rep.error(where, "needs `repo` or `url`")
    if item.get("repo") is not None and not REPO_RE.match(str(item["repo"])):
        rep.error(where, f"`repo` must be owner/name, got {item['repo']!r}")
    if item.get("url") is not None:
        check_url(rep, where, item["url"])
    check_text(rep, where, "description", item.get("description"))
    if item.get("strengths") is not None:
        check_text(rep, where, "strengths", item["strengths"], max_words=30)
    if item.get("note") is not None and not isinstance(item["note"], str):
        rep.error(where, "`note` must be a string")
    hw = item.get("hardware")
    if hw is not None:
        if not isinstance(hw, list):
            rep.error(where, "`hardware` must be a list")
        else:
            for h in hw:
                if h not in HARDWARE:
                    rep.error(where, f"unknown hardware {h!r} (use {', '.join(HARDWARE)})")
    if item.get("closed") is not None and not isinstance(item["closed"], bool):
        rep.error(where, "`closed` must be true or false")
    if kind == "learning" and item.get("kind") not in LEARNING_KINDS:
        rep.error(where, f"`kind` must be one of {', '.join(sorted(LEARNING_KINDS))}")
    if item.get("hf") is not None and not re.match(r"^((spaces|datasets)/)?[\w.-]+/[\w.-]+$", str(item["hf"])):
        rep.error(where, f"bad `hf` id {item['hf']!r}")
    check_repo_stats(rep, where, item.get("repo"), item, stats)
    if item.get("hf") and stats["hf"].get(item["hf"], {}).get("missing"):
        rep.error(where, f"Hugging Face id {item['hf']} not found")


def check_repo_stats(rep: Report, where: str, repo, item: dict, stats: dict, research_code: bool = False):
    if not repo or not REPO_RE.match(str(repo)):
        return
    rec = stats["github"].get(str(repo).lower())
    if rec is None:
        rep.warn(where, f"no stats for {repo}: run `refresh --missing-only`")
        return
    if rec.get("missing"):
        rep.error(where, f"GitHub repo {repo} not found")
        return
    if rec["canonical"].lower() != str(repo).lower():
        rep.warn(where, f"{repo} moved to {rec['canonical']} (fix with `check --fix-renames`)")
    elif rec["canonical"] != repo:
        rep.warn(where, f"{repo} is spelled {rec['canonical']} on GitHub (fix with `check --fix-renames`)")
    if research_code:
        return  # paper code is often archived or finished; that is not a reason to drop the paper
    if rec.get("archived") and not item.get("note"):
        rep.warn(where, f"{repo} is archived; remove it or add a `note`")
    if rec.get("fork") and not item.get("note"):
        rep.warn(where, f"{repo} is a fork; link the upstream, or add a `note` if it is its own project")
    pushed = rec.get("pushed_at")
    if pushed and not rec.get("archived"):
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(pushed.replace("Z", "+00:00"))
        if age.days > STALE_DAYS and not item.get("note"):
            rep.warn(where, f"{repo} has had no push for {age.days} days; remove it or add a `note`")


def norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def check_paper(rep: Report, where: str, item: dict, stats: dict):
    for key in item:
        if key not in PAPER_FIELDS:
            rep.error(where, f"unknown field `{key}`")
    if not isinstance(item.get("title"), str) or not item["title"].strip():
        rep.error(where, "missing `title`")
    aid = item.get("arxiv")
    if not isinstance(aid, str):
        rep.error(where, f"`arxiv` must be a quoted string, got {aid!r} (unquoted ids lose trailing zeros)")
        return
    if not ARXIV_RE.match(aid):
        rep.error(where, f"bad arXiv id {aid!r}")
        return
    check_text(rep, where, "note", item.get("note"), max_words=35)
    if item.get("code") is not None:
        if not REPO_RE.match(str(item["code"])):
            rep.error(where, f"`code` must be owner/name, got {item['code']!r}")
        else:
            check_repo_stats(rep, where + " [code]", item["code"], item, stats, research_code=True)
    rec = stats["arxiv"].get(aid)
    if rec is None:
        rep.warn(where, f"no stats for arXiv {aid}: run `refresh --missing-only`")
    elif rec.get("missing"):
        rep.error(where, f"arXiv {aid} not found")
    elif rec.get("title") and norm_title(rec["title"]) != norm_title(item.get("title", "")):
        rep.error(where, f"title does not match arXiv {aid}: {rec['title']!r}")


def cmd_check(args) -> int:
    stats = load_stats()
    rep = Report()
    seen_urls: dict[str, str] = {}
    seen_repos: dict[str, str] = {}
    seen_arxiv: dict[str, str] = {}
    renames: dict[str, str] = {}
    for page, conf in PAGES.items():
        ids = set()
        for cat in load_page(page):
            path = cat["_path"]
            fname = rel(path)
            if not FILE_RE.match(path.name):
                rep.error(fname, "file name must look like NN-some-id.yml")
            for key in cat:
                if key not in CATEGORY_FIELDS and key != "_path":
                    rep.error(fname, f"unknown category field `{key}`")
            if not ID_RE.match(str(cat.get("id", ""))):
                rep.error(fname, f"bad or missing `id` {cat.get('id')!r}")
            if cat.get("id") in ids:
                rep.error(fname, f"duplicate category id {cat['id']!r}")
            ids.add(cat.get("id"))
            if not cat.get("title"):
                rep.error(fname, "missing `title`")
            if not cat.get("description"):
                rep.warn(fname, "missing `description`")
            if cat.get("items") and cat.get("sections"):
                rep.error(fname, "use `items` or `sections`, not both")
            if cat.get("layout") not in (None, "table", "list"):
                rep.error(fname, f"`layout` must be table or list, got {cat['layout']!r}")
            sec_titles = [sec.get("title") for sec in cat.get("sections") or []]
            for title in sorted({t for t in sec_titles if sec_titles.count(t) > 1}):
                rep.error(fname, f"two sections are titled {title!r}; merge them")
            for sec in cat.get("sections") or []:
                for key in sec:
                    if key not in SECTION_FIELDS:
                        rep.error(fname, f"unknown section field `{key}` in {sec.get('title')!r}")
                if not sec.get("title"):
                    rep.error(fname, "section without `title`")
                if not sec.get("items"):
                    rep.warn(fname, f"section {sec.get('title')!r} has no items")
            for sec, items in sections_of(cat):
                if not isinstance(items, list):
                    rep.error(fname, "`items` must be a list")
                    continue
                for item in items:
                    if not isinstance(item, dict):
                        rep.error(fname, f"item is not a mapping: {item!r}")
                        continue
                    label = item.get("name") or item.get("title") or "?"
                    where = f"{fname} [{label}]"
                    if conf["kind"] == "paper":
                        check_paper(rep, where, item, stats)
                        aid = str(item.get("arxiv"))
                        if aid in seen_arxiv:
                            rep.error(where, f"arXiv {aid} also listed at {seen_arxiv[aid]}")
                        seen_arxiv[aid] = where
                    else:
                        check_list_item(rep, where, item, conf["kind"], stats)
                        if item.get("repo") or item.get("url"):
                            url = item_url(item).rstrip("/").lower()
                            scope = page + ":" + url
                            if scope in seen_urls:
                                rep.error(where, f"same link as {seen_urls[scope]}")
                            seen_urls[scope] = where
                        repo = str(item.get("repo") or "").lower()
                        if repo and page == "list":
                            if repo in seen_repos:
                                rep.warn(where, f"{item['repo']} also supplies stars to {seen_repos[repo]}")
                            seen_repos[repo] = where
                    for key in ("repo", "code"):
                        rec = stats["github"].get(str(item.get(key) or "").lower())
                        if rec and rec.get("canonical") and rec["canonical"] != item[key]:
                            renames[item[key]] = rec["canonical"]

    rejected = load_rejected()
    for entry in rejected["repos"]:
        r = str(entry.get("repo", "")).lower()
        if r in seen_repos:
            rep.warn(rel(REJECTED_PATH), f"{entry['repo']} is rejected but listed at {seen_repos[r]}")
    for entry in rejected["papers"]:
        a = str(entry.get("arxiv", ""))
        if a in seen_arxiv:
            rep.warn(rel(REJECTED_PATH), f"arXiv {a} is rejected but listed at {seen_arxiv[a]}")

    if args.fix_renames and renames:
        fix_renames(renames)
        print(f"Rewrote {len(renames)} renamed repos; run `refresh --missing-only` next.", file=sys.stderr)

    for line in rep.errors + rep.warnings:
        print(line)
    print(f"\n{len(rep.errors)} errors, {len(rep.warnings)} warnings", file=sys.stderr)
    if rep.errors or (args.strict and rep.warnings):
        return 1
    return 0


def fix_renames(renames: dict[str, str]) -> None:
    for page in PAGES.values():
        for path in sorted(page["dir"].glob("*.yml")):
            text = path.read_text(encoding="utf-8")
            new = text
            for old, canon in renames.items():
                new = re.sub(
                    rf"^(\s*-?\s*(?:repo|code):\s*['\"]?){re.escape(old)}(['\"]?\s*)$",
                    lambda m: m.group(1) + canon + m.group(2),
                    new,
                    flags=re.M,
                )
            if new != text:
                path.write_text(new, encoding="utf-8")
                print(f"  updated {rel(path)}", file=sys.stderr)


# --------------------------------------------------------------------------- find / lookup

DEFAULT_TOPICS = [
    "local-llm", "local-ai", "llm-inference", "inference-engine", "llama-cpp", "gguf", "ollama", "vllm",
    "llm-serving", "mlx", "quantization", "speculative-decoding", "on-device-ai", "edge-ai", "self-hosted-ai",
    "coding-agent", "ai-agents", "text-to-speech", "speech-recognition", "comfyui", "rag", "vlm", "llm-eval",
]


def cmd_find(args) -> int:
    return {"github": find_github, "arxiv": find_arxiv, "hf-papers": find_hf_papers}[args.source](args)


def excluded() -> tuple[set[str], dict[str, str]]:
    index = listed_index()
    rejected = load_rejected()
    rej = {str(e.get("repo", "")).lower(): e.get("reason", "") for e in rejected["repos"]}
    rej.update({str(e.get("arxiv", "")): e.get("reason", "") for e in rejected["papers"]})
    return set(index), rej


def find_github(args) -> int:
    headers = gh_headers()
    listed, rejected = excluded()
    terms = []
    for topic in args.topic or ([] if args.query else DEFAULT_TOPICS):
        terms.append((f"topic:{topic}", f"topic:{topic}"))
    for q in args.query or []:
        terms.append((q, f"query:{q}"))
    quals = f" stars:>={args.min_stars}"
    if args.pushed_after:
        quals += f" pushed:>={args.pushed_after}"
    if args.created_after:
        quals += f" created:>={args.created_after}"
    quals += " fork:false archived:false"
    found: dict[str, dict] = {}
    for q, label in terms:
        url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode(
            {"q": q + quals, "sort": "stars", "order": "desc", "per_page": min(args.limit, 100)}
        )
        status, body = http(url, headers=headers)
        for _ in range(3):  # the search limit resets every minute; wait it out rather than skip the term
            if status != 403 or b"rate limit" not in body.lower():
                break
            print(f"search rate limit hit; waiting 61 s before {label!r}", file=sys.stderr)
            time.sleep(61)
            status, body = http(url, headers=headers)
        if status != 200:
            print(f"search {label!r} returned {status}: {body[:200]!r}", file=sys.stderr)
            continue
        for repo in json.loads(body).get("items", []):
            name = repo["full_name"]
            if name.lower() in listed or name.lower() in rejected:
                continue
            rec = found.setdefault(
                name,
                {
                    "stars": repo["stargazers_count"],
                    "created": repo["created_at"][:10],
                    "pushed": repo["pushed_at"][:10],
                    "description": (repo.get("description") or "").strip(),
                    "via": [],
                },
            )
            rec["via"].append(label)
        time.sleep(2.2)  # search API allows 30 requests a minute
    rows = sorted(found.items(), key=lambda kv: -kv[1]["stars"])[: args.limit]
    if args.json:
        print(json.dumps([{"repo": k, **v} for k, v in rows], indent=1))
        return 0
    for name, rec in rows:
        print(f"{fmt_num(rec['stars']):>7}  {name:<45} created {rec['created']}  pushed {rec['pushed']}")
        print(f"         {rec['description'][:150]}")
        print(f"         via {', '.join(rec['via'])}")
    print(f"\n{len(rows)} candidates not on the list (and not in data/rejected.yml)", file=sys.stderr)
    return 0


def find_arxiv(args) -> int:
    listed, rejected = excluded()
    cats = "(cat:cs.CL OR cat:cs.LG OR cat:cs.AI OR cat:cs.DC OR cat:cs.AR OR cat:cs.PF)"
    found: dict[str, dict] = {}
    for q in args.query:
        phrase = f'all:"{q}"' if " " in q and not re.search(r"\b(AND|OR|ANDNOT)\b|:", q) else q
        params = urllib.parse.urlencode(
            {
                "search_query": f"({phrase}) AND {cats}",
                "sortBy": "submittedDate",
                "sortOrder": "descending",
                "max_results": args.limit * 3,
            }
        )
        status, body = http(f"https://export.arxiv.org/api/query?{params}", timeout=90)
        if status != 200:
            print(f"arXiv search {q!r} returned {status}", file=sys.stderr)
            continue
        for entry in parse_arxiv_feed(body):
            if args.since and entry["published"] < args.since:
                continue
            if entry["id"] in listed or entry["id"] in rejected:
                continue
            found.setdefault(entry["id"], {**entry, "via": []})["via"].append(q)
        time.sleep(3)
    ids = list(found)
    upvotes = fetch_hf_upvotes(ids) if ids else {}
    rows = sorted(found.values(), key=lambda e: e["published"], reverse=True)  # newest first ...
    rows = sorted(rows, key=lambda e: -upvotes.get(e["id"], 0))[: args.limit]  # ... within equal upvotes
    if args.json:
        print(json.dumps([{**r, "hf_upvotes": upvotes.get(r["id"], 0)} for r in rows], indent=1))
        return 0
    for e in rows:
        print(f"{e['id']:<12} {e['published']}  🤗 {upvotes.get(e['id'], 0):<4} {e['title'][:110]}")
    print(f"\n{len(rows)} papers not on the list, sorted by Hugging Face upvotes", file=sys.stderr)
    return 0


DEFAULT_PAPER_MATCH = (
    r"quantiz|inference|decod|kv[- ]?cache|speculative|small (language )?model|distill|loop|recurren|recurs|"
    r"mixture[- ]of[- ]experts|\bmoe\b|attention|benchmark|on[- ]device|edge|efficien|sparse|sparsity|prun|serving|"
    r"long[- ]context|state[- ]space|mamba|linear attention|latency|throughput|test[- ]time|reasoning|kernel|gpu"
)


def find_hf_papers(args) -> int:
    listed, rejected = excluded()
    match = re.compile(args.match or DEFAULT_PAPER_MATCH, re.I)
    today = dt.date.today()
    days = [today - dt.timedelta(days=i) for i in range(args.days)]

    def one(day: dt.date):
        status, body = http(f"https://huggingface.co/api/daily_papers?date={day.isoformat()}&limit=100", retries=2)
        return json.loads(body) if status == 200 else []

    found: dict[str, dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for batch in pool.map(one, days):
            for rec in batch:
                paper = rec.get("paper") or {}
                aid = paper.get("id")
                title = " ".join((paper.get("title") or rec.get("title") or "").split())
                if not aid or aid in listed or aid in rejected:
                    continue
                if paper.get("upvotes", 0) < args.min_upvotes:
                    continue
                if not match.search(title + " " + (paper.get("summary") or "")[:600]):
                    continue
                found[aid] = {
                    "id": aid,
                    "title": title,
                    "upvotes": paper.get("upvotes", 0),
                    "published": (paper.get("publishedAt") or "")[:10],
                    "github": paper.get("githubRepo"),
                }
    rows = sorted(found.values(), key=lambda r: -r["upvotes"])[: args.limit]
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    for r in rows:
        gh = f"  {r['github']}" if r.get("github") else ""
        print(f"{r['id']:<12} {r['published']}  🤗 {r['upvotes']:<4} {r['title'][:100]}{gh}")
    print(f"\n{len(rows)} Hugging Face daily papers from the last {args.days} days not on the list", file=sys.stderr)
    return 0


def cmd_lookup(args) -> int:
    index = listed_index()
    rejected = load_rejected()
    rej = {str(e.get("repo", "")).lower(): e for e in rejected["repos"]}
    rej.update({str(e.get("arxiv", "")): e for e in rejected["papers"]})
    for target in args.targets:
        aid = norm_arxiv(target)
        if ARXIV_RE.match(aid):
            meta = fetch_arxiv_meta([aid]).get(aid, {})
            cites = fetch_citations([aid]).get(aid)
            up = fetch_hf_upvotes([aid]).get(aid)
            print(f"arXiv {aid}")
            if meta.get("missing"):
                print("  NOT FOUND on arXiv")
            else:
                print(f"  title:     {meta.get('title')}")
                print(f"  published: {meta.get('published')}  authors: {', '.join(meta.get('authors', []))}")
            print(f"  citations: {cites[0] if cites else 'unknown'}{f' ({cites[1]})' if cites else ''}  hf upvotes: {up}")
            key = aid
        else:
            repo = norm_repo(target)
            if not REPO_RE.match(repo):
                print(f"{target}: not a GitHub repo or arXiv id")
                continue
            rec = fetch_github([repo]).get(repo, {"missing": True})
            print(f"GitHub {repo}")
            if rec.get("missing"):
                print("  NOT FOUND")
            else:
                if rec["canonical"] != repo:
                    print(f"  canonical: {rec['canonical']}  (use this spelling)")
                print(f"  stars: {rec['stars']}  archived: {rec['archived']}  fork: {rec['fork']}  pushed: {rec['pushed_at']}")
                print(f"  description: {rec.get('description')}")
            key = (rec.get("canonical") or repo).lower()
        places = index.get(key) or index.get(key.lower()) or []
        print(f"  listed: {'; '.join(sorted(set(places))) if places else 'no'}")
        if key in rej:
            print(f"  rejected: {rej[key].get('reason')} ({rej[key].get('date')})")
    return 0


# --------------------------------------------------------------------------- CLI


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("refresh", help="fetch stars, likes, arXiv metadata and citations into data/stats.json")
    p.add_argument("--only", action="append", choices=["github", "hf", "papers"], help="limit to one source")
    p.add_argument("--missing-only", action="store_true", help="only fetch entries that have no numbers yet")
    p.set_defaults(func=cmd_refresh)

    p = sub.add_parser("build", help="render README.md and papers/*.md")
    p.add_argument("--check", action="store_true", help="exit 1 if the generated files are out of date")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("check", help="validate data/ and report problem entries")
    p.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    p.add_argument("--fix-renames", action="store_true", help="rewrite repos GitHub reports as renamed")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("find", help="list candidates that are not on the list yet")
    fsub = p.add_subparsers(dest="source", required=True)
    g = fsub.add_parser("github", help="GitHub search, sorted by stars")
    g.add_argument("--topic", action="append", help="GitHub topic (repeatable); default: a local-AI topic set")
    g.add_argument("--query", action="append", help="free-text search (repeatable)")
    g.add_argument("--min-stars", type=int, default=300)
    g.add_argument("--pushed-after", help="YYYY-MM-DD")
    g.add_argument("--created-after", help="YYYY-MM-DD")
    g.add_argument("--limit", type=int, default=40)
    g.add_argument("--json", action="store_true")
    a = fsub.add_parser("arxiv", help="arXiv search, newest first, ranked by Hugging Face upvotes")
    a.add_argument("--query", action="append", required=True, help='phrase or arXiv query, e.g. "looped transformer"')
    a.add_argument("--since", help="YYYY-MM-DD")
    a.add_argument("--limit", type=int, default=25)
    a.add_argument("--json", action="store_true")
    h = fsub.add_parser("hf-papers", help="Hugging Face daily papers, ranked by upvotes")
    h.add_argument("--days", type=int, default=14)
    h.add_argument("--match", help="regex over title and abstract; default: inference/efficiency terms")
    h.add_argument("--min-upvotes", type=int, default=10)
    h.add_argument("--limit", type=int, default=40)
    h.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_find)

    p = sub.add_parser("lookup", help="numbers and list status for repos or arXiv ids")
    p.add_argument("targets", nargs="+", help="owner/name, GitHub URL, arXiv id or arXiv URL")
    p.set_defaults(func=cmd_lookup)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
