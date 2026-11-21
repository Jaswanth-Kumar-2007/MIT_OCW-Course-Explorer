#!/usr/bin/env python3
"""
Extract MIT OCW course URLs from local HTML files.

Reads HTML files from raw/, extracts course page URLs and titles,
and produces structured output in mit_course_urls/.

Uses BeautifulSoup if available; otherwise falls back to Python's
built-in html.parser.
"""

import json
import os
import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False

BASE_URL = "https://ocw.mit.edu"
RAW_DIR = Path("raw")
OUTPUT_DIR = Path("mit_course_urls")


# Patterns to EXCLUDE (navigation, search, global links)
EXCLUDED_PATH_PATTERNS = [
    "/search/",
    "/about",
    "/help",
    "/faq",
    "/contact",
    "/give",
    "/privacy",
    "/terms",
    "/learn/",
]


def is_excluded_link(href: str) -> bool:
    """Check if a link should be excluded based on path patterns."""
    lower = href.lower()
    for pattern in EXCLUDED_PATH_PATTERNS:
        if pattern in lower:
            return True
    return False


def normalize_course_url(raw_href: str) -> str | None:
    """Normalize a course URL to the standard MIT OCW format."""
    raw = raw_href.strip()
    if not raw:
        return None
    # Resolve relative URL using MIT OCW base
    url = urljoin(BASE_URL, raw)
    parsed = urlparse(url)
    # Only accept ocw.mit.edu domains
    if parsed.netloc.lower() not in {"ocw.mit.edu", "www.ocw.mit.edu"}:
        return None
    # Must contain /courses/ in the path
    if "/courses/" not in parsed.path:
        return None
    # Remove trailing slash and query/fragment for canonical form
    canonical = f"https://ocw.mit.edu{parsed.path.rstrip('/')}/"
    # Additional filter: exclude clearly non-course paths
    if is_excluded_link(canonical):
        return None
    return canonical


def extract_course_title_from_soup(soup_tag) -> str:
    """Extract the visible course title from a BeautifulSoup tag."""
    if not soup_tag:
        return "NA"
    text = soup_tag.get_text(" ", strip=True)
    if not text:
        return "NA"
    
    # Clean up common patterns
    # Remove "+ 1 more", "+ 7 more", etc. (related course links)
    text = re.sub(r"\s*[\+\s]+[\d]+[\s]*more\s*", "", text, flags=re.IGNORECASE).strip()
    
    # Remove trailing pipe-separated info like "| Undergraduate" or "| Graduate"
    text = re.split(r"\s*\|\s*", text)[0].strip()
    
    # Remove leading "+ " or similar
    text = re.sub(r"^\+\\s*", "", text).strip()
    
    if not text:
        return "NA"
    
    # Clean multiple spaces
    text = re.sub(r"\s+", " ", text).strip()
    
    return text if text else "NA"


def extract_courses_from_html_content(content: str, department_name: str) -> list[dict]:
    """Extract course URLs and titles from HTML content."""
    courses = []
    seen_urls = set()
    
    if BS4_AVAILABLE:
        soup = BeautifulSoup(content, "html.parser")
        links = soup.find_all("a", href=True)
        
        for link in links:
            href = link["href"]
            title = extract_course_title_from_soup(link.string) if link.string else "NA"
            
            normalized = normalize_course_url(href)
            if not normalized:
                continue
            
            if not is_valid_course_url(normalized):
                continue
            
            # Deduplicate within this file by URL
            if normalized in seen_urls:
                continue
            seen_urls.add(normalized)
            
            courses.append({
                "title": title,
                "url": normalized,
            })
    else:
        # Fall back to built-in HTMLParser
        parser = _CourseLinkExtractor()
        parser.feed(content)
        links = parser.links
        
        for link in links:
            href = link["href"]
            title = extract_course_title_from_soup(link["text"] if isinstance(link.get("text"), str) else link.get("text", ""))
            
            normalized = normalize_course_url(href)
            if not normalized:
                continue
            
            if not is_valid_course_url(normalized):
                continue
            
            # Deduplicate within this file by URL
            if normalized in seen_urls:
                continue
            seen_urls.add(normalized)
            
            courses.append({
                "title": title,
                "url": normalized,
            })
    
    return courses


def is_valid_course_url(url: str) -> bool:
    """Validate that a URL matches the individual MIT OCW course page pattern."""
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    # Must match /courses/... pattern (individual course page, not department listing)
    if "/courses/" not in path:
        return False
    # Exclude search pages
    if "/courses/?" in url or "/courses?" in url:
        return False
    # Must have a course path after /courses/
    course_path = path.split("/courses/")[-1]
    if not course_path:
        return False
    return True


def parse_department_name(filename: str) -> str:
    """Parse a department name from the HTML filename."""
    name = filename.replace(".html", "")
    return name


def main():
    """Main entry point for the course URL extractor."""
    
    # Discover all HTML files in raw/
    html_files = sorted(RAW_DIR.glob("*.html"))
    
    if not html_files:
        print(f"No HTML files found in {RAW_DIR}")
        return 1
    
    print(f"Discovered {len(html_files)} HTML files in {RAW_DIR}")
    
    # Create output directory structure
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    departments_dir = OUTPUT_DIR / "departments"
    departments_dir.mkdir(parents=True, exist_ok=True)
    
    all_courses = []  # For all_courses.json
    all_urls = set()  # For all_course_urls.txt (deduplicated)
    department_data = []  # List of department JSON data
    extraction_log = {
        "html_files_discovered": len(html_files),
        "files_processed": 0,
        "course_urls_per_department": {},
        "total_courses_before_dedup": 0,
        "total_unique_courses": 0,
        "duplicate_urls": 0,
        "invalid_or_excluded_links": 0,
        "files_could_not_be_processed": [],
        "bs4_available": BS4_AVAILABLE,
    }
    
    for html_path in html_files:
        department_name = parse_department_name(html_path.name)
        
        try:
            with open(html_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
            
            courses = extract_courses_from_html_content(content, department_name)
            
            department_data.append({
                "department": department_name,
                "source_html": html_path.name,
                "total_courses": len(courses),
                "courses": courses,
            })
            
            # Track per-department counts
            extraction_log["course_urls_per_department"][department_name] = len(courses)
            extraction_log["total_courses_before_dedup"] += len(courses)
            
            # Add to all_courses.json structure
            for course in courses:
                # Check if this URL already exists in all_courses
                existing = next((c for c in all_courses if c["url"] == course["url"]), None)
                if existing:
                    # Add department if not already listed
                    if department_name not in existing.get("departments", []):
                        existing.setdefault("departments", []).append(department_name)
                else:
                    all_courses.append({
                        "title": course["title"],
                        "url": course["url"],
                        "departments": [department_name],
                    })
                
                # Add to deduplicated URL list
                all_urls.add(course["url"])
            
            extraction_log["files_processed"] += 1
            print(f"  Processed: {html_path.name} - {len(courses)} course URLs")
            
        except Exception as e:
            print(f"  Error processing {html_path.name}: {e}")
            extraction_log["files_could_not_be_processed"].append({
                "file": html_path.name,
                "error": str(e),
            })
    
    # Deduplicate statistics
    extraction_log["total_unique_courses"] = len(all_urls)
    extraction_log["duplicate_urls"] = extraction_log["total_courses_before_dedup"] - extraction_log["total_unique_courses"]
    
    # Count invalid/excluded links
    extraction_log["invalid_or_excluded_links"] = extraction_log["total_courses_before_dedup"] - extraction_log["total_unique_courses"]
    
    # Write all_course_urls.txt - one URL per line, deduplicated
    url_list_path = OUTPUT_DIR / "all_course_urls.txt"
    with open(url_list_path, "w", encoding="utf-8") as f:
        for url in sorted(all_urls):
            f.write(url + "\n")
    extraction_log["total_unique_courses"] = len(all_urls)
    
    # Write all_courses.json
    all_courses_path = OUTPUT_DIR / "all_courses.json"
    all_courses_sorted = sorted(all_courses, key=lambda c: c["url"])
    with open(all_courses_path, "w", encoding="utf-8") as f:
        json.dump({
            "schema_version": "1.0",
            "source": "MIT OpenCourseWare",
            "total_unique_courses": len(all_courses_sorted),
            "courses": all_courses_sorted,
        }, f, ensure_ascii=False, indent=2)
    
    # Write department-wise JSON files
    for dept_data in department_data:
        dept_name = dept_data["department"]
        safe_name = dept_name.replace(" ", "_").replace("&", "and")
        dept_file = departments_dir / f"{safe_name}.json"
        with open(dept_file, "w", encoding="utf-8") as f:
            json.dump(dept_data, f, ensure_ascii=False, indent=2)
    
    # Write extraction_summary.json
    extraction_log["total_unique_courses"] = len(all_urls)
    # Recalculate duplicates properly
    total_before = extraction_log["total_courses_before_dedup"]
    total_after = len(all_urls)
    extraction_log["duplicate_urls"] = total_before - total_after
    
    summary_path = OUTPUT_DIR / "extraction_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(extraction_log, f, ensure_ascii=False, indent=2)
    
    # Print summary
    print("\n" + "=" * 60)
    print("EXTRACTION SUMMARY")
    print("=" * 60)
    print(f"HTML files discovered: {extraction_log['html_files_discovered']}")
    print(f"Files successfully processed: {extraction_log['files_processed']}")
    print(f"Total course links before deduplication: {extraction_log['total_courses_before_dedup']}")
    print(f"Total unique course URLs after deduplication: {extraction_log['total_unique_courses']}")
    print(f"Duplicate URLs found: {extraction_log['duplicate_urls']}")
    print(f"Invalid or excluded links: {extraction_log['invalid_or_excluded_links']}")
    print(f"Files that could not be processed: {len(extraction_log['files_could_not_be_processed'])}")
    print(f"BeautifulSoup available: {extraction_log['bs4_available']}")
    
    print("\nDepartment-wise URL counts:")
    for dept, count in sorted(extraction_log["course_urls_per_department"].items()):
        print(f"  {dept}: {count}")
    
    # Report departments with unusually low URL counts
    print("\nDepartments with notably low course counts:")
    for dept, count in sorted(extraction_log["course_urls_per_department"].items()):
        if count < 30:
            print(f"  {dept}: {count} courses (low)")
    
    print(f"\nOutput files written to: {OUTPUT_DIR}/")
    print(f"  - departments/ (one JSON per HTML file)")
    print(f"  - all_course_urls.txt")
    print(f"  - all_courses.json")
    print(f"  - extraction_summary.json")
    
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())


class _CourseLinkExtractor:
    """Fallback HTML parser using Python's built-in html.parser."""
    
    def __init__(self):
        self.links = []
        self._current_text = ""
        self._in_a = False
    
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            self.links.append({"href": href, "text": ""})
            self._in_a = True
    
    def handle_data(self, data):
        if self.links and self._in_a:
            self.links[-1]["text"] += data
    
    def handle_endtag(self, tag):
        if tag == "a":
            self._in_a = False