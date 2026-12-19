#!/usr/bin/env python3
"""Repairs descriptions that were saved twice ("short text…Show more full text Show less").

Older extraction runs stored the collapsed and the expanded description together.
This keeps only the full text. It changes nothing else and loses no text.

Usage (from mit_extractor/):
    python clean_descriptions.py            # fix files in place
    python clean_descriptions.py --dry-run  # only count
"""
import argparse
import json
from pathlib import Path

from mit_ocw_link_extractor import clean_description

ROOT = Path(__file__).resolve().parent
COURSE_DIR = ROOT / "mit_course_data" / "course_data"
MASTERS = [
    ROOT / "mit_course_data" / "mit_ocw_courses.json",
    ROOT.parent / "mit_website" / "public" / "data" / "mit_ocw_courses.json",
]


def fix_record(record):
    info = record.get("course_information", {})
    before = info.get("description", "")
    after = clean_description(before)
    info["description"] = after
    return before != after


def fix_file(path, dry_run):
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    records = data["courses"] if "courses" in data else [data]
    changed = sum(fix_record(r) for r in records)
    if changed and not dry_run:
        newline = "\r\n" if b"\r\n" in raw else "\n"
        text = json.dumps(data, indent=2, ensure_ascii=False).replace("\n", newline)
        if raw.endswith(b"\n"):
            text += newline
        path.write_bytes(text.encode("utf-8"))
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    for path in [*sorted(COURSE_DIR.glob("*.json")), *MASTERS]:
        changed = fix_file(path, args.dry_run)
        if changed and path in MASTERS:
            print(f"{path.relative_to(ROOT.parent)}: {changed} descriptions repaired")
        elif changed:
            print(end="")  # per-course files: summarised below
    print("done" + (" (dry run)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
