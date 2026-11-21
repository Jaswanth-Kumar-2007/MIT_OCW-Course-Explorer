# MIT OCW Course Extractor

## A. Project Overview

This project contains a Playwright-based Python extractor for MIT OpenCourseWare (OCW) course pages. It reads a validated course URL catalogue and extracts course-page information into structured JSON files.

**What it does:**
- Loads course URLs from `mit_course_urls/all_courses.json` (default) or a TXT file with one URL per line.
- Preserves catalogue metadata, including cross-listed department associations, for each input course.
- Visits course pages with Playwright (Chromium) and extracts:
  - course title, course number, cross-listed course numbers
  - semester/year, level
  - description
  - instructors, departments, topics, learning resource types
  - sidebar/navigation links (course-scoped)
  - page headings
- Saves one JSON file per course, a combined JSON dataset, a checkpoint file, and a CSV run log.
- Supports resume/checkpointing, retry of failed loads, batch limits, visible browser mode, and forced re-extraction.

**What it does not do:**
- It does **not** crawl or extract the contents of individual section pages such as Syllabus, Readings, Lectures, Assignments, or Exams. It only collects course-page information and section navigation links.
- It does **not** modify the validated URL collection in `mit_course_urls/`.
- It does **not** start a full 2,554-course extraction automatically; you control when to run it.

## B. Project Structure

```text
mit_extractor/
├── README.md
├── extract_mit_course_urls.py          # URL-collection helper script (HTML -> URL catalogue)
├── mit_ocw_link_extractor.py           # Playwright course-page extractor (v2.1)
├── mit_ocw_link_extractor.py.bak       # Backup copy
├── mit_course_urls/                    # Validated URL collection (do not modify)
│   ├── all_courses.json                # Default extractor input
│   ├── all_course_urls.txt             # Plain URL list
│   ├── extraction_summary.json
│   ├── departments/                    # 38 department JSON files
│   └── validation/
│       ├── validation_report.json
│       ├── validation_report.txt
│       └── url_consistency_report.csv
├── raw/                                # Raw department HTML files used for URL collection
├── raw_courses/                        # Raw course-related files (if present)
├── mit_course_data/                    # Extraction output directory (created/used by extractor)
│   ├── course_data/                    # One JSON per extracted course
│   ├── mit_ocw_courses.json            # Combined extracted dataset
│   ├── extraction_checkpoint.json      # Resume/checkpoint state
│   └── extraction_log.csv              # Per-run CSV log
├── checkpoints/                        # Legacy/auxiliary checkpoint directory (if present)
├── logs/                               # Legacy/auxiliary logs (if present)
└── .venv/                              # Optional local virtual environment (if present)
```

## C. Requirements

- **Python:** Python 3.10+ recommended (the script uses modern type syntax such as `list[str]` and `str | None`).
- **Playwright Python package:** required for browser automation.
- **Chromium browser for Playwright:** required (`playwright install chromium`).
- **Standard library only for the rest:** `argparse`, `csv`, `json`, `re`, `sys`, `time`, `datetime`, `pathlib`, `typing`, `urllib.parse`.

The existing project may already include a local `.venv/`. Check before creating a new one.

## D. Installation (Ubuntu/Linux)

Run these commands from a terminal.

1. Navigate to the project directory:

```bash
cd /home/jaswanthkumarkamireddi/Desktop/Inter_IIT/MIT_Data/mit_extractor
```

2. (Optional) Create a virtual environment if you do not want to use an existing one:

```bash
python3 -m venv .venv
```

3. Activate the virtual environment:

```bash
source .venv/bin/activate
```

4. Install dependencies:

```bash
python3 -m pip install --upgrade pip
python3 -m pip install playwright
```

5. Install the required Playwright browser:

```bash
python3 -m playwright install chromium
```

If you want to use the existing `.venv` already present in this project, activate it in step 3 instead of creating a new one.

## E. Input Dataset

### Default input

The extractor defaults to:

```text
mit_course_urls/all_courses.json
```

This file is the validated course catalogue produced from the URL collection/validation workflow.

### Dataset details

- **2,554 unique course URLs** across **38 department collections** (as recorded in the validated catalogue).
- Each course record includes at least:
  - `title`
  - `url`
  - `departments` (list; may contain multiple departments for cross-listed courses)

### Cross-listed departments

Cross-listed courses appear in multiple departments. The extractor preserves these catalogue associations in the extracted output as:

```json
"catalogue_departments": [
  "Electrical Engineering and Computer Science",
  "Mathematics"
]
```

The extractor also preserves `course_information.departments`. Catalogue departments are kept and webpage-detected departments are merged in without dropping catalogue associations.

### Optional TXT input

The extractor also supports a plain text input file with one MIT OCW course URL per line. Use `--input` to point to a TXT file. TXT input does not include catalogue department metadata; extracted department fields will come from webpage extraction.

## F. Running the Extractor

All commands below assume you are in:

```bash
cd /home/jaswanthkumarkamireddi/Desktop/Inter_IIT/MIT_Data/mit_extractor
```

Activate your virtual environment first if needed:

```bash
source .venv/bin/activate
```

### 1. Extract all courses (default input/output)

```bash
python3 mit_ocw_link_extractor.py
```

This reads `mit_course_urls/all_courses.json` and writes output to `mit_course_data/`.

### 2. Extract only the first 5 courses for testing

```bash
python3 mit_ocw_link_extractor.py --limit 5
```

### 3. Extract the first 10 courses

```bash
python3 mit_ocw_link_extractor.py --limit 10
```

### 4. Run with the browser visible

```bash
python3 mit_ocw_link_extractor.py --limit 5 --show-browser
```

### 5. Resume an interrupted extraction

```bash
python3 mit_ocw_link_extractor.py
```

Resume is the default behavior. The extractor reads `mit_course_data/extraction_checkpoint.json` and skips URLs already completed with existing per-course JSON files.

### 6. Retry failed courses

```bash
python3 mit_ocw_link_extractor.py --retry-failed
```

This includes URLs previously marked as failed in the checkpoint.

### 7. Force re-extraction when explicitly needed

```bash
python3 mit_ocw_link_extractor.py --force
```

Use `--force` only when you intentionally want to re-extract URLs even if they are already completed.

### 8. Run with a custom input file

JSON input:

```bash
python3 mit_ocw_link_extractor.py --input mit_course_urls/all_courses.json
```

TXT input:

```bash
python3 mit_ocw_link_extractor.py --input mit_course_urls/all_course_urls.txt
```

### 9. Run with a custom output directory

```bash
python3 mit_ocw_link_extractor.py --output-dir mit_course_data_test
```

## G. Output Files

When using the default output directory (`mit_course_data/`), the extractor produces:

```text
mit_course_data/
├── course_data/
│   └── <course-slug>.json
├── mit_ocw_courses.json
├── extraction_checkpoint.json
└── extraction_log.csv
```

### `course_data/<course-slug>.json`
One JSON record per successfully extracted course (including partial/retired/not-found records when written). Contains source URL, extraction metadata, `catalogue_departments`, `course_information`, `section_navigation`, `sidebar`, and `page_headings`.

### `mit_ocw_courses.json`
Combined dataset containing all available extracted course records referenced by the current checkpoint/input run. Includes schema/source metadata and a `courses` array.

### `extraction_checkpoint.json`
Resume state. Tracks completed URLs and failed URLs, along with timestamps/errors and input metadata. Used to avoid re-extracting completed courses on normal reruns.

### `extraction_log.csv`
Append-only per-run log with columns:

```text
time,url,status,http_status,title,output_file,warnings,error
```

## H. Extraction Status

The extractor records these statuses in course records / logs:

- **`success`** — Course page loaded and key fields/navigation were extracted without triggering the partial fallback condition.
- **`partial`** — Course page loaded, but important information is missing (for example, title missing or section navigation not found). The record is still saved.
- **`failed_to_load`** — The page could not be loaded or evaluated after retries. A failure stub is not written over an existing good per-course JSON file; the failure is recorded in checkpoint/log.
- **`retired_or_not_found`** — The page returned 404 or contains OCW retired/not-found markers.

The run log/checkpoint may also contain **`exception`** for unexpected per-course errors caught by the batch loop. This indicates an exception was logged and the batch continued.

## I. Troubleshooting

### Playwright browser installation errors

If you see browser-missing errors, install Chromium:

```bash
python3 -m playwright install chromium
```

### Browser launch errors

- Ensure Playwright is installed in the active environment.
- Ensure Chromium was installed for the same environment/user.
- Try `--show-browser` to observe launch behavior.
- On Linux servers/containers, missing system dependencies can cause launch failures; install Playwright dependencies as needed for your environment.

### Network timeouts

- Increase timeout (milliseconds): `--timeout 90000`
- Increase retries for load failures: `--retries 3`
- Rerun the same command; checkpoint/resume will skip completed courses.

### Interrupted extraction

If the process is interrupted (Ctrl+C, network drop, terminal closed), rerun:

```bash
python3 mit_ocw_link_extractor.py
```

The checkpoint and per-course JSON files allow safe resume.

### Missing course data

Some OCW pages may have incomplete metadata. The extractor records warnings in the course JSON and may mark the record as `partial`. Check `extraction_log.csv` and the individual course JSON file.

### Failed URLs

- Check `mit_course_data/extraction_log.csv` for status/error/warnings.
- Check `mit_course_data/extraction_checkpoint.json` under `failed`.
- Retry failed URLs only:

```bash
python3 mit_ocw_link_extractor.py --retry-failed
```

### How to resume safely

- Use the same `--input` and `--output-dir` as the original run.
- Do **not** use `--force` unless you intentionally want to re-extract completed courses.
- Keep `extraction_checkpoint.json` and `course_data/` together in the output directory.

## J. Expected Extraction Workflow

For a full run of the 2,554-course catalogue:

1. The extractor loads and validates records from `mit_course_urls/all_courses.json`.
2. It deduplicates URLs while preserving all catalogue department associations.
3. It creates/uses `mit_course_data/` and loads any existing checkpoint.
4. For each pending course URL, it launches/uses Playwright, loads the course page, and extracts course-page metadata and section navigation links.
5. After each course, it saves/updates per-course JSON (for non-load-failure records), appends run-log rows, and writes the checkpoint.
6. If interrupted, rerunning the same command resumes from remaining pending/failed-as-configured URLs.
7. At the end of the run, it writes `mit_ocw_courses.json` as the combined dataset.

**Important:** This is a course-page extraction stage. Section-page content extraction (visiting individual Syllabus, Readings, Lectures, Assignments, Exams pages and extracting their contents) is a future stage.
