#!/usr/bin/env python3
"""
MIT OCW course extractor driven by a plain-text URL list (v2.1, fixed).

Input: a text file with one MIT OCW course URL per line, or a JSON file
  with course records (all_courses.json format).

Outputs (inside --output-dir):
  course_data/<course-slug>.json     one record per course
  mit_ocw_courses.json               all records combined
  extraction_checkpoint.json         resume state
  extraction_log.csv                 per-run log (appended)

Install:
  python3 -m pip install playwright
  python3 -m playwright install chromium

Run (direct, no files needed; JSON printed to terminal):
  python3 mit_ocw_link_extractor.py https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/
  python3 mit_ocw_link_extractor.py LINK1 LINK2 --save out.json

Run (batch from a URL list file):
  python3 mit_ocw_link_extractor.py
  python3 mit_ocw_link_extractor.py --show-browser
  python3 mit_ocw_link_extractor.py --limit 5          # first 5 pending URLs
  python3 mit_ocw_link_extractor.py --retry-failed     # pending + previously failed
  python3 mit_ocw_link_extractor.py --force            # redo everything
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

# --------------------------------------------------------------------------
# Defaults
# --------------------------------------------------------------------------
DEFAULT_URL_FILE = Path("mit_course_urls/all_courses.json")
DEFAULT_OUTPUT_DIR = Path("mit_course_data")
BASE_URL = "https://ocw.mit.edu"
SCHEMA_VERSION = "2.1"

COURSE_PATH_RE = re.compile(r"^/courses/([^/]+)")
SEASON_RE = r"(?:Spring|Summer|Fall|Winter|January\s+IAP|IAP)"
TERM_RE = re.compile(r"\b({})\s+(\d{{4}})\b".format(SEASON_RE), re.I)
LEVEL_RE = re.compile(r"\b(Undergraduate|Graduate)\b", re.I)
# "1.203J / 6.281J | Fall 2006 | Graduate"
BANNER_RE = re.compile(
    rf"^[ \t]*(?P<numbers>[A-Za-z0-9][A-Za-z0-9.\-/, \t]*?)[ \t]*\|[ \t]*"
    rf"(?P<term>{SEASON_RE}[ \t]+\d{{4}})[ \t]*(?:\|[ \t]*(?P<level>[A-Za-z ,]+?))?[ \t]*$",
    re.I | re.M,
)
COURSE_NUMBER_RE = re.compile(r"^[A-Za-z0-9]{1,5}\.[A-Za-z0-9\-]+$")

RETIRED_MARKERS = (
    "page you requested was not found",
    "content may have been retired",
    "page not found",
)


# --------------------------------------------------------------------------
# Generic helpers
# --------------------------------------------------------------------------


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


_SHOW_MORE_RE = re.compile(r"^.*?…?\s*Show more\s*(?P<full>.*?)\s*Show less\s*$", re.S)
_TRAILING_SHOW_MORE_RE = re.compile(r"\s*Show more$")


def clean_description(text: str) -> str:
    """Turn 'short text…Show more full text Show less' into 'full text'.

    Older runs saved the collapsed and the expanded description together.
    If only the collapsed text was saved, just remove the trailing button label.
    """
    text = text or ""
    match = _SHOW_MORE_RE.match(text)
    if match:
        return match.group("full")
    return _TRAILING_SHOW_MORE_RE.sub("", text)


def scalar(value: Any) -> str:
    text = clean_text(str(value)) if value is not None else ""
    return text if text else "NA"


def uniq_list(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        item = clean_text(item)
        if item and item.upper() != "NA" and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def normalize_course_url(raw: str) -> str | None:
    """Reduce any OCW URL (course home, /pages/..., query, fragment) to
    https://ocw.mit.edu/courses/<slug/> so duplicates collapse."""
    raw = raw.strip()
    if not raw or raw.startswith("#"):
        return None
    parsed = urlparse(urljoin(BASE_URL + "/", raw))
    if parsed.netloc.lower() not in {"ocw.mit.edu", "www.ocw.mit.edu"}:
        return None
    match = COURSE_PATH_RE.match(parsed.path)
    if not match:
        return None
    return "{}/courses/{}/".format(BASE_URL, match.group(1))


def course_slug(url: str) -> str:
    match = COURSE_PATH_RE.match(urlparse(url).path)
    slug = match.group(1) if match else "course"
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", slug)
    return slug[:150] or "course"


def read_urls(path: Path) -> list[str]:
    if not path.exists():
        raise FileNotFoundError("URL list not found: %s" % path)
    found: list[str] = []
    seen: set[str] = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.search(r"https?://[^\s\"'<>,]+|/courses/[^\s\"'<>,]+", line)
        if not match:
            continue
        url = normalize_course_url(match.group(0).rstrip("),;]"))
        if url and url not in seen:
            seen.add(url)
            found.append(url)
    return found


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


# --------------------------------------------------------------------------
# JSON input (all_courses.json)
# --------------------------------------------------------------------------


def read_courses_json(path: Path) -> list[dict[str, Any]]:
    """Read course records from all_courses.json.

    Supports the validated catalogue structure:
    {
        "schema_version": "1.0",
        "source": "MIT OpenCourseWare",
        "total_unique_courses": 2554,
        "courses": [
            {
                "title": "Course Title",
                "url": "https://ocw.mit.edu/courses/example-course/",
                "departments": ["Department1", "Department2"]
            }
        ]
    }

    Invalid/malformed records are reported and skipped; they do not abort the run.
    """
    if not path.exists():
        raise FileNotFoundError("JSON input not found: %s" % path)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError("Cannot parse JSON input %s: %s" % (path, exc)) from exc

    if isinstance(data, list):
        courses = data
    elif isinstance(data, dict):
        courses = data.get("courses", [])
    else:
        raise ValueError("Expected a JSON object or list in %s" % path)

    if not isinstance(courses, list):
        raise ValueError("Expected 'courses' list in JSON input %s" % path)

    records: list[dict[str, Any]] = []
    invalid = 0
    for i, c in enumerate(courses):
        if not isinstance(c, dict):
            invalid += 1
            print("WARNING: Skipping malformed record at index %d: expected object" % i)
            continue

        raw_url = c.get("url", "")
        if not isinstance(raw_url, str) or not raw_url.strip():
            invalid += 1
            print("WARNING: Skipping record at index %d: missing URL" % i)
            continue

        normalized = normalize_course_url(raw_url)
        if not normalized:
            invalid += 1
            print("WARNING: Skipping record at index %d: invalid MIT OCW course URL: %r" % (i, raw_url))
            continue

        title = c.get("title", "")
        if not isinstance(title, str):
            title = str(title)

        depts_raw = c.get("departments", [])
        departments: list[str] = []
        if isinstance(depts_raw, list):
            for d in depts_raw:
                if isinstance(d, str) and clean_text(d):
                    departments.append(clean_text(d))
        elif isinstance(depts_raw, str) and clean_text(depts_raw):
            departments = [clean_text(depts_raw)]

        records.append(
            {
                "url": normalized,
                "title": clean_text(title),
                "departments": uniq_list(departments),
            }
        )

    if invalid:
        print("WARNING: Skipped %d malformed/missing-URL record(s) from %s" % (invalid, path))
    return records


def load_input_urls(args: argparse.Namespace) -> list[dict[str, Any]]:
    """Load course records from input, supporting both TXT and JSON formats.

    Returns list of dicts with keys: url, title, departments.
    Invalid records are reported but do not crash the run.
    """
    records: list[dict[str, Any]] = []

    json_path = Path(args.input)
    is_json = json_path.suffix.lower() == ".json"

    if is_json:
        try:
            json_records = read_courses_json(json_path)
            print("Loaded %d course records from JSON input: %s" % (len(json_records), json_path))
            records.extend(json_records)
        except FileNotFoundError:
            print("ERROR: Input file not found: %s" % json_path)
            raise
        except ValueError as exc:
            print("ERROR: %s" % exc)
            raise
    else:
        try:
            txt_records = read_urls(json_path)
            for url in txt_records:
                records.append({"url": url, "title": "", "departments": []})
            print("Loaded %d course records from TXT input: %s" % (len(records), json_path))
        except FileNotFoundError:
            print("ERROR: Input file not found: %s" % json_path)
            raise

    # Deduplicate by URL, preserving all department associations
    seen: dict[str, int] = {}
    deduped: list[dict[str, Any]] = []
    duplicates = 0
    for rec in records:
        url = rec.get("url", "")
        if not isinstance(url, str) or not url.strip():
            continue
        if url in seen:
            duplicates += 1
            existing = deduped[seen[url]]
            for d in rec.get("departments", []) or []:
                if isinstance(d, str) and clean_text(d) and clean_text(d) not in existing.get("departments", []):
                    existing.setdefault("departments", []).append(clean_text(d))
            existing["departments"] = uniq_list(existing.get("departments", []))
            if not existing.get("title") and rec.get("title"):
                existing["title"] = rec["title"]
            continue
        seen[url] = len(deduped)
        deduped.append(
            {
                "url": url,
                "title": clean_text(rec.get("title", "")),
                "departments": uniq_list(rec.get("departments", []) or []),
            }
        )

    if duplicates:
        print("Deduplicated %d duplicate URL(s); preserved department associations." % duplicates)
    print("Total unique course URLs after dedup: %d" % len(deduped))
    return deduped


# --------------------------------------------------------------------------
# Field parsers
# --------------------------------------------------------------------------


def parse_course_number_from_url(url: str) -> str:
    """Slug -> OCW course number.
    1-203j-...     -> 1.203J      18-01sc-...  -> 18.01SC
    21l-011-...    -> 21L.011     mas-s62-...  -> MAS.S62
    res-6-006-...  -> RES.6-006   res-tll-004  -> RES.TLL-004
    """
    match = COURSE_PATH_RE.match(urlparse(url).path)
    if not match:
        return "NA"
    toks = match.group(1).lower().split("-")
    if len(toks) < 2:
        return "NA"
    t0, t1 = toks[0], toks[1]
    t2 = toks[2] if len(toks) > 2 else ""
    num_like = r"[a-z]?\d+[a-z]*"
    if re.fullmatch(r"\d{1,2}[a-z]{0,2}", t0) and re.fullmatch(num_like, t1):
        return "{}.{}".format(t0.upper(), t1.upper())
    if t0.isalpha():
        if re.fullmatch(r"\d+", t1) and re.fullmatch(r"\d+[a-z]*", t2):
            return "{}.{}-{}".format(t0.upper(), t1, t2.upper())  # res-6-006
        if t0 == "res" and t1.isalpha() and re.fullmatch(r"\d+[a-z]*", t2):
            return "{}.{}-{}".format(t0.upper(), t1.upper(), t2.upper())  # res-tll-004
        if re.fullmatch(num_like, t1) and re.search(r"\d", t1):
            return "{}.{}".format(t0.upper(), t1.upper())  # esd-216j, mas-s62
    return "NA"


def parse_term_from_slug(url: str) -> tuple[str, str]:
    match = COURSE_PATH_RE.match(urlparse(url).path)
    if not match:
        return "NA", "NA"
    m = re.search(r"(spring|summer|fall|winter|january-iap|iap)-(\d{4})", match.group(1), re.I)
    if not m:
        return "NA", "NA"
    season = m.group(1).replace("-", " ")
    year = m.group(2)
    return normalize_semester(season), year


def normalize_semester(value: str) -> str:
    value = clean_text(value).lower()
    if "iap" in value:
        return "January IAP"
    return value.title() if value else "NA"


def parse_term(text: str) -> tuple[str, str]:
    m = TERM_RE.search(text or "")
    if not m:
        return "NA", "NA"
    return normalize_semester(m.group(1)), m.group(2)


def parse_level(text: str) -> str:
    found = uniq_list([m.group(1).capitalize() for m in LEVEL_RE.finditer(text or "")])
    return ", ".join(found) if found else "NA"


def parse_banner(body_text: str) -> dict[str, Any]:
    """Parse '1.203J / 6.281J | Fall 2006 | Graduate' style header line."""
    for m in BANNER_RE.finditer(body_text or ""):
        numbers = [n.strip() for n in re.split(r"[/,]", m.group("numbers")) if n.strip()]
        numbers = [n.upper() for n in numbers if COURSE_NUMBER_RE.match(n)]
        if numbers:
            return {"numbers": numbers, "term": m.group("term"), "level": m.group("level") or ""}
    return {"numbers": [], "term": "", "level": ""}


def pick_title(data: dict[str, Any]) -> str:
    h1 = clean_text(data.get("h1"))
    if h1 and h1.lower() not in {"mit opencourseware", "ocw"}:
        return h1
    for key in ("og_title", "doc_title"):
        value = clean_text(data.get(key))
        if value:
            first = value.split("|")[0].strip()
            if first and first.lower() != "mit opencourseware":
                return first
    return "NA"


def department_from_title(doc_title: str) -> list[str]:
    parts = [p.strip() for p in (doc_title or "").split("|")]
    if len(parts) == 3 and parts[2].lower() == "mit opencourseware" and parts[1]:
        return [parts[1]]
    return []


def build_course_information(data: dict[str, Any], url: str, catalogue_departments: list[str] | None = None) -> dict[str, Any]:
    fields = data.get("fields") or {}
    body_text = data.get("body_text") or ""
    banner = parse_banner(body_text)

    # Course number: banner (handles cross-listing) -> URL slug -> NA
    numbers = banner["numbers"]
    course_number = numbers[0] if numbers else parse_course_number_from_url(url)
    cross_listed = numbers[1:]

    # Term: "As Taught In" field -> banner -> slug
    semester, year = parse_term(" ".join(fields.get("as taught in", [])))
    if semester == "NA":
        semester, year = parse_term(banner["term"])
    if semester == "NA":
        semester, year = parse_term_from_slug(url)

    # Level: "Level" field -> banner
    level = parse_level(" ".join(fields.get("level", [])))
    if level == "NA":
        level = parse_level(banner["level"])

    description = clean_description(clean_text(" ".join(fields.get("course description", []))))
    if not description:
        description = clean_text(data.get("meta_description"))

    # Departments: preserve catalogue associations from input, then add webpage-detected
    dept_field = uniq_list(fields.get("departments", []))
    webpage_departments = dept_field if dept_field else department_from_title(data.get("doc_title", ""))

    # Build final departments list: catalogue first, then webpage-detected (without duplicates)
    if catalogue_departments:
        final_departments = list(dict.fromkeys(catalogue_departments + webpage_departments))
    else:
        final_departments = webpage_departments

    return {
        "title": scalar(pick_title(data)),
        "course_number": scalar(course_number),
        "cross_listed_numbers": cross_listed,
        "semester": semester,
        "year": year,
        "level": level,
        "description": scalar(description),
        "instructors": uniq_list(fields.get("instructors", [])),
        "departments": final_departments,
        "topics": uniq_list(fields.get("topics", [])),
        "learning_resource_types": uniq_list(fields.get("learning resource types", [])),
    }


def is_calendar(title: str, url: str) -> bool:
    return title.casefold() == "calendar" or bool(re.search(r"/calendar/?$", urlparse(url).path.lower()))


def build_navigation(data: dict[str, Any], base_path: str) -> list[dict[str, str]]:
    """Course-scoped section links only: no global nav, no other courses, no Calendar."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for link in data.get("links") or []:
        title = clean_text(link.get("title"))
        url = (link.get("url") or "").split("#")[0]
        if not title or not url:
            continue
        if not urlparse(url).path.startswith(base_path):
            continue
        if is_calendar(title, url):
            continue
        key = url.rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": title, "url": url})
    return out


# --------------------------------------------------------------------------
# Browser-side extraction
# --------------------------------------------------------------------------
# One evaluate() call replaces hundreds of slow per-element round trips.
# Uses textContent (not innerText) so collapsed/hidden sidebar items are
# still read, and strips icon-font ligature text that would pollute values.
EXTRACT_JS = r"""
(base) => {
  const clean = s => (s || "").replace(/\s+/g, " ").trim();
  const STRIP = "script,style,svg,i,.material-icons,.material-symbols-outlined,[aria-hidden='true']";
  const textOf = el => {
    const c = el.cloneNode(true);
    c.querySelectorAll(STRIP).forEach(n => n.remove());
    return clean(c.textContent);
  };
  const uniq = arr => { const seen = new Set(); return arr.filter(x => x && !seen.has(x) && seen.add(x)); };

  const QUERY_LABELS = ["instructors", "departments", "as taught in", "level",
                        "topics", "learning resource types", "course description"];
  const STOP_LABELS = QUERY_LABELS.concat(["course info", "download course", "related content"]);
  const SEL = "h1,h2,h3,h4,h5,h6,dt,div,span,p,strong,b,th,label";
  const norm = t => t.replace(/:$/, "").trim().toLowerCase();
  const isLabel = el => el.textContent.length < 80 && STOP_LABELS.includes(norm(textOf(el)));
  const hasLabel = el => isLabel(el) || [...el.querySelectorAll(SEL)].some(isLabel);

  const collect = (sibs, mode) => {
    const out = [];
    for (const s of sibs) {
      if (mode === "text") { out.push(textOf(s)); continue; }
      const anchors = s.tagName === "A" ? [s] : [...s.querySelectorAll("a")];
      const lis = [...s.querySelectorAll("li")];
      const items = anchors.length ? anchors : (lis.length ? lis : [s]);
      items.forEach(x => out.push(textOf(x)));
    }
    return uniq(out);
  };

  // Walk up from the label until it has following siblings; those hold the values.
  const valuesAfter = (el, r, mode) => {
    let node = el;
    for (let depth = 0; depth < 4 && node && node !== r; depth++, node = node.parentElement) {
      let s = node.nextElementSibling;
      if (!s) continue;
      const sibs = [];
      while (s && !hasLabel(s)) { sibs.push(s); s = s.nextElementSibling; }
      return collect(sibs, mode);
    }
    return [];
  };

  const root = document.querySelector("main, [role='main'], #course-content") || document.body;

  const fields = {};
  for (const lab of QUERY_LABELS) {
    let found = [];
    for (const r of [root, document.body]) {
      for (const el of r.querySelectorAll(SEL)) {
        if (!isLabel(el) || norm(textOf(el)) !== lab) continue;
        const v = valuesAfter(el, r, lab === "course description" ? "text" : "items");
        if (v.length) { found = v; break; }
      }
      if (found.length) break;
    }
    fields[lab] = found;
  }

  // Resource types are not links or list items; each one has its own element.
  // Without this they were read as one joined string.
  const typeItems = uniq([...document.querySelectorAll(".learning-resource-type-item")].map(textOf));
  if (typeItems.length) fields["learning resource types"] = typeItems;

  // The page shows a shortened description with a "Show more" button; the full
  // text sits in a hidden element. Read that, so the text is not repeated.
  const expanded = document.querySelector("#expanded-description");
  if (expanded) {
    const paragraphs = [...expanded.querySelectorAll("p")].map(textOf).filter(Boolean);
    const full = paragraphs.length ? paragraphs.join(" ") : textOf(expanded).replace(/\s*Show less$/, "");
    if (full) fields["course description"] = [full];
  }

  // ---- course-scoped links (never global nav, never other courses) ----
  const inBase = a => {
    try {
      const u = new URL(a.href, location.href);
      return u.hostname === location.hostname && u.pathname.startsWith(base);
    } catch (e) { return false; }
  };
  const here = location.href.split("#")[0];
  const linkInfo = a => ({
    title: textOf(a) || clean(a.getAttribute("aria-label") || a.getAttribute("title") || ""),
    url: a.href,
  });

  const navSel = "nav, aside, [id*='nav'], [class*='sidebar'], [class*='course-nav'], [class*='side-nav']";
  let best = null, bestN = 0;
  for (const el of document.querySelectorAll(navSel)) {
    const n = [...el.querySelectorAll("a[href]")].filter(inBase).length;
    if (n > 0 && n >= bestN) { best = el; bestN = n; }
  }
  const scope = best ? [...best.querySelectorAll("a[href]")] : [...document.querySelectorAll("a[href]")];
  const links = scope.filter(inBase)
    .filter(a => !(a.href.includes("#") && a.href.split("#")[0] === here))
    .map(linkInfo);

  const describe = el => el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") +
    ((typeof el.className === "string" && el.className.trim())
      ? "." + el.className.trim().split(/\s+/).join(".") : "");

  const metaContent = sel => { const m = document.querySelector(sel); return m ? clean(m.getAttribute("content")) : ""; };
  const h1 = root.querySelector("h1") || document.querySelector("h1");

  return {
    h1: h1 ? textOf(h1) : "",
    doc_title: clean(document.title),
    og_title: metaContent("meta[property='og:title']"),
    meta_description: metaContent("meta[name='description']") || metaContent("meta[property='og:description']"),
    body_text: (document.body.innerText || document.body.textContent || "").slice(0, 30000),
    fields: fields,
    links: links,
    nav_fallback: !best,
    sidebar_selector: best ? describe(best) : "",
    sidebar_text: best ? (best.innerText || best.textContent || "") : "",
    headings: uniq([...root.querySelectorAll("h1,h2,h3,h4")].map(textOf)).slice(0, 250),
  };
}
"""


# --------------------------------------------------------------------------
# Page extraction
# --------------------------------------------------------------------------


def empty_record(
    url: str,
    status: str,
    http_status: str,
    error: str,
    catalogue_departments: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "source": "MIT OpenCourseWare",
        "source_url": url,
        "final_url": url,
        "extracted_at": now_iso(),
        "http_status": http_status,
        "extraction_status": status,
        "page_error": error,
        "warnings": [],
        "catalogue_departments": list(catalogue_departments or []),
        "course_information": {
            "title": "NA",
            "course_number": parse_course_number_from_url(url),
            "cross_listed_numbers": [],
            "semester": "NA",
            "year": "NA",
            "level": "NA",
            "description": "NA",
            "instructors": [],
            "departments": list(catalogue_departments or []),
            "topics": [],
            "learning_resource_types": [],
        },
        "sidebar": {"text_blocks": [], "links": []},
        "section_navigation": [],
        "page_headings": [],
    }


def extract_course_page(
    page,
    url: str,
    timeout_ms: int,
    catalogue_departments: list[str] | None = None,
) -> dict[str, Any]:
    catalogue_departments = list(catalogue_departments or [])
    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    except Exception as exc:  # do NOT keep parsing a stale / blank page
        return empty_record(url, "failed_to_load", "NA", str(exc)[:500], catalogue_departments)

    http_status = str(response.status) if response is not None else "NA"
    if response is not None and response.status == 404:
        return empty_record(url, "retired_or_not_found", http_status, "NA", catalogue_departments)
    if response is not None and response.status >= 400:
        return empty_record(
            url, "failed_to_load", http_status, "HTTP %d" % response.status, catalogue_departments
        )

    # Let client-side rendering settle; neither wait is fatal.
    try:
        page.wait_for_selector("h1", timeout=10000)
    except Exception:
        pass
    try:
        page.wait_for_load_state("networkidle", timeout=7000)
    except Exception:
        pass

    base_path = urlparse(url).path
    try:
        data = page.evaluate(EXTRACT_JS, base_path)
    except Exception as exc:
        return empty_record(
            url,
            "failed_to_load",
            http_status,
            "evaluate failed: %s" % str(exc)[:400],
            catalogue_departments,
        )

    record = empty_record(url, "success", http_status, "NA", catalogue_departments)
    record["final_url"] = page.url
    info = build_course_information(data, url, catalogue_departments)
    nav = build_navigation(data, base_path)

    lower = ((data.get("body_text") or "") + " " + (data.get("h1") or "")).lower()
    if any(marker in lower for marker in RETIRED_MARKERS):
        record["extraction_status"] = "retired_or_not_found"
        return record

    sidebar_lines = [clean_text(x) for x in (data.get("sidebar_text") or "").splitlines()]
    sidebar_lines = [x for x in sidebar_lines if x and x.casefold() != "calendar"]

    record["course_information"] = info
    record["section_navigation"] = nav
    record["sidebar"] = {
        "text_blocks": (
            [{"selector": data.get("sidebar_selector", ""), "text": " | ".join(sidebar_lines)}]
            if sidebar_lines else []
        ),
        "links": nav,
    }
    record["page_headings"] = [h for h in (data.get("headings") or []) if h.casefold() != "calendar"]

    warnings: list[str] = []
    if info["title"] == "NA":
        warnings.append("title not found")
    if info["course_number"] == "NA":
        warnings.append("course_number not found")
    if info["description"] == "NA":
        warnings.append("description not found")
    if not info["instructors"]:
        warnings.append("instructors not found")
    if not info["departments"]:
        warnings.append("departments not found")
    if not info["topics"]:
        warnings.append("topics not found")
    if not nav:
        warnings.append("section navigation not found")
    elif data.get("nav_fallback"):
        warnings.append("no sidebar container found; used all course-scoped links on page")
    record["warnings"] = warnings

    if info["title"] == "NA" or not nav:
        record["extraction_status"] = "partial"
    return record


# --------------------------------------------------------------------------
# CSV logging
# --------------------------------------------------------------------------


def append_csv_log(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["time", "url", "status", "http_status", "title", "output_file", "warnings", "error"]
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


# --------------------------------------------------------------------------
# CLI helpers
# --------------------------------------------------------------------------


def format_warnings(warnings: list[str]) -> str:
    if not warnings:
        return ""
    return "; ".join(warnings)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Extract MIT OCW course information from course links.")
    p.add_argument("urls", nargs="*", help="Course link(s). If given, no files are needed: JSON is printed.")
    p.add_argument("--save", type=Path, default=None, help="With links given: also write the JSON to this file.")
    p.add_argument("--input", type=Path, default=DEFAULT_URL_FILE)
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    p.add_argument("--show-browser", action="store_true")
    p.add_argument("--limit", type=int, default=0, help="Process at most N pending URLs this run.")
    p.add_argument("--retry-failed", action="store_true", help="Also retry URLs that failed earlier.")
    p.add_argument("--force", action="store_true", help="Re-extract every URL, ignoring the checkpoint.")
    p.add_argument("--timeout", type=int, default=45000, help="Navigation timeout in ms.")
    p.add_argument("--retries", type=int, default=2, help="Extra attempts for load failures.")
    p.add_argument("--delay", type=float, default=1.0, help="Seconds between course pages.")
    return p.parse_args()


def extract_with_retries(page, url: str, args: argparse.Namespace, catalogue_departments: list[str | None] | None = None) -> dict[str, Any]:
    record = extract_course_page(page, url, args.timeout, catalogue_departments)
    attempt = 0
    while record["extraction_status"] == "failed_to_load" and attempt < args.retries:
        attempt += 1
        wait = 2 * attempt
        time.sleep(wait)
        record = extract_course_page(page, url, args.timeout, catalogue_departments)
    return record


def new_page(p, args: argparse.Namespace):
    browser = p.chromium.launch(headless=not args.show_browser)
    context = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US")
    context.route(
        "**/*",
        lambda route: route.abort()
        if route.request.resource_type in {"image", "media", "font"}
        else route.continue_(),
    )
    page = context.new_page()
    page.set_default_timeout(args.timeout)
    return browser, context, page


def run_direct(args: argparse.Namespace) -> int:
    """Links given on the command line: extract, print JSON to stdout, write no files."""
    urls: list[str] = []
    for raw in args.urls:
        url = normalize_course_url(raw)
        if not url:
            print("Skipping (not an OCW course link): %s" % raw, file=sys.stderr)
        elif url not in urls:
            urls.append(url)
    if not urls:
        print("No valid MIT OCW course links given.", file=sys.stderr)
        return 2

    from playwright.sync_api import sync_playwright

    records: list[dict[str, Any]] = []
    with sync_playwright() as p:
        browser, context, page = new_page(p, args)
        for i, url in enumerate(urls, start=1):
            print("[%d/%d] %s" % (i, len(urls)), file=sys.stderr)
            record = extract_with_retries(page, url, args)
            warn = format_warnings(record.get("warnings"))
            print("    -> %s %s" % (record["extraction_status"], warn), file=sys.stderr)
            records.append(record)
            if i < len(urls):
                time.sleep(max(0.0, args.delay))
        context.close()
        browser.close()

    text = json.dumps(records[0] if len(records) == 1 else records, ensure_ascii=False, indent=2)
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(text, encoding="utf-8")
        print("Saved: %s" % args.save, file=sys.stderr)
    print(text)
    return 0


def main() -> int:
    args = parse_args()
    if args.urls:
        return run_direct(args)

    # Load course records from input (TXT or JSON)
    records = load_input_urls(args)

    output_dir: Path = args.output_dir
    per_course_dir = output_dir / "course_data"
    per_course_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output_dir / "extraction_checkpoint.json"
    combined_path = output_dir / "mit_ocw_courses.json"
    log_path = output_dir / "extraction_log.csv"

    checkpoint = load_json(checkpoint_path, {"completed": {}, "failed": {}})
    completed: dict[str, Any] = checkpoint.get("completed", {})
    failed: dict[str, Any] = checkpoint.get("failed", {})

    records_by_url: dict[str, dict[str, Any]] = {}
    for existing_file in per_course_dir.glob("*.json"):
        try:
            rec = json.loads(existing_file.read_text(encoding="utf-8"))
            if rec.get("source_url"):
                records_by_url[rec["source_url"]] = rec
        except Exception:
            continue

    # Build todo list from loaded records, respecting checkpoint
    # Each todo item is (url, catalogue_departments) tuple
    todo: list[tuple[str, list[str]]] = []
    catalogue_map: dict[str, list[str]] = {}  # url -> departments from input
    for rec in records:
        url = rec["url"]
        if not url:
            continue
        depts = rec.get("departments", []) or []
        catalogue_map[url] = depts
        if args.force:
            todo.append((url, depts))
        elif url in completed and url in records_by_url:
            continue
        elif url in failed and not args.retry_failed:
            continue
        else:
            todo.append((url, depts))

    if args.limit > 0:
        todo = todo[: args.limit]

    print("Input records: %d" % len(records))
    print("Already completed: %d" % sum(1 for u in records if u["url"] in completed and u["url"] in records_by_url))
    print("Previously failed: %d" % sum(1 for u in records if u["url"] in failed))
    print("Queued this run: %d" % len(todo))
    print("Output directory: %s" % output_dir)

    from playwright.sync_api import sync_playwright  # imported here so helpers are testable without it

    run_rows: list[dict[str, str]] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=not args.show_browser)
            context = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US")
            # Skip heavy assets; text/DOM is all we need.
            context.route(
                "**/*",
                lambda route: route.abort()
                if route.request.resource_type in {"image", "media", "font"}
                else route.continue_(),
            )
            page = context.new_page()
            page.set_default_timeout(args.timeout)

            for index, (url, catalogue_departments) in enumerate(todo, start=1):
                print("[%d/%d] %s" % (index, len(todo), url), file=sys.stderr)
                output_file = per_course_dir / ("%s.json" % course_slug(url))
                try:
                    record = extract_course_page(page, url, args.timeout, catalogue_departments=catalogue_map.get(url, []))
                    attempt = 0
                    while record["extraction_status"] == "failed_to_load" and attempt < args.retries:
                        attempt += 1
                        wait = 2 * attempt
                        print("    load failed (%s...); retry %d/%d in %ds" % (record["page_error"][:80], attempt, args.retries, wait), file=sys.stderr)
                        time.sleep(wait)
                        record = extract_course_page(page, url, args.timeout, catalogue_departments=catalogue_map.get(url, []))

                    status = record["extraction_status"]
                    title = record["course_information"].get("title", "NA")

                    if status == "failed_to_load":
                        # Don't overwrite a previously good file with a failure stub.
                        failed[url] = {
                            "attempted_at": now_iso(),
                            "status": status,
                            "error": record.get("page_error", "NA"),
                        }
                    else:
                        save_json(output_file, record)
                        records_by_url[url] = record
                        completed[url] = record["extracted_at"]
                        failed.pop(url, None)

                    run_rows.append({
                        "time": now_iso(), "url": url, "status": status,
                        "http_status": str(record.get("http_status", "NA")),
                        "title": str(title), "output_file": str(output_file),
                        "warnings": format_warnings(record.get("warnings")),
                        "error": str(record.get("page_error", "NA")),
                    })
                    print("    -> %s | %s | %s" % (status, record["course_information"].get("course_number"), title), file=sys.stderr)
                except Exception as exc:
                    failed[url] = {"attempted_at": now_iso(), "status": "exception", "error": str(exc)[:500]}
                    run_rows.append({
                        "time": now_iso(), "url": url, "status": "exception", "http_status": "NA",
                        "title": "NA", "output_file": str(output_file), "warnings": "",
                        "error": str(exc)[:500],
                    })
                    print("    ERROR: %s" % exc, file=sys.stderr)

                save_json(checkpoint_path, {
                    "updated_at": now_iso(),
                    "input_file": str(args.input),
                    "total_input_urls": len(records),
                    "completed": completed,
                    "failed": failed,
                })
                time.sleep(max(0.0, args.delay))

            context.close()
            browser.close()
    except KeyboardInterrupt:
        print("\nInterrupted; progress saved. Re-run to resume.")
    finally:
        append_csv_log(log_path, run_rows)
        # Build and save combined dataset even on interruption.
        combined_records = []
        seen_urls: set[str] = set()
        for rec in records:
            url = rec.get("url") if isinstance(rec, dict) else rec
            if not isinstance(url, str):
                continue
            if url in records_by_url and url not in seen_urls:
                seen_urls.add(url)
                combined_records.append(records_by_url[url])

        output_dir.mkdir(parents=True, exist_ok=True)
        save_json(combined_path, {
            "schema_version": SCHEMA_VERSION,
            "source": "MIT OpenCourseWare",
            "input_file": str(args.input),
            "generated_at": now_iso(),
            "total_input_urls": len(records),
            "total_course_records": len(combined_records),
            "courses": combined_records,
        })

    print("\nExtraction finished.")
    print("Course JSON files: %s" % per_course_dir)
    print("Combined JSON: %s" % combined_path)
    print("Checkpoint: %s" % checkpoint_path)
    print("Run log: %s" % log_path)
    print("Completed records available: %d" % len(combined_records))
    print("Failed URLs in checkpoint: %d" % len(failed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())