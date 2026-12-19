# MIT OpenCourseWare – Course Data Extraction & Explorer

A two-part educational resource discovery project built around [MIT OpenCourseWare (OCW)](https://ocw.mit.edu/): a Python/Playwright pipeline for collecting and extracting course metadata, and a React + TypeScript frontend for browsing and searching the resulting dataset.

## Table of Contents

- [Project Overview](#project-overview)
  - [A. MIT Course Extractor](#a-mit-course-extractor)
  - [B. MIT OCW Website](#b-mit-ocw-website)
- [Project Architecture](#project-architecture)
  - [Directory Structure](#directory-structure)
  - [Data Flow](#data-flow)
- [Dataset Information](#dataset-information)
- [Installation and Execution](#installation-and-execution)
  - [Extractor](#extractor)
  - [Website](#website)
- [Technology Stack](#technology-stack)
- [Known Issues](#known-issues)
- [Licensing and Attribution](#licensing-and-attribution)
- [Future Development](#future-development)
- [Subproject Documentation](#subproject-documentation)

## Project Overview

This repository contains two related projects that work together as an end-to-end workflow: extract MIT OCW course data into structured JSON, then serve that data through a local course explorer interface.

### A. MIT Course Extractor

**Location:** [`mit_extractor/`](./mit_extractor/)

The extractor is a Playwright-based Python project for building and maintaining a structured MIT OCW course dataset. It covers the data-collection and extraction side of the platform.

**Implemented capabilities:**

- **Course URL collection** — Collects MIT OCW course URLs across departments (department HTML/raw inputs and generated URL catalogues under `mit_course_urls/`).
- **Course metadata extraction** — Visits individual course pages and extracts available course-page information, including title, course number, cross-listed course numbers, semester/year, level, description, instructors, departments, topics, and learning resource types.
- **Navigation and page structure** — Preserves sidebar text/link information, course-scoped section navigation links, and page headings where available.
- **Catalogue association preservation** — Preserves input catalogue department associations, including cross-listed courses, as `catalogue_departments`.
- **Per-course JSON output** — Saves each extracted course as a separate JSON file in `mit_course_data/course_data/`.
- **Master catalogue generation** — Combines extracted course records into a master dataset (`mit_ocw_courses.json`).
- **Validation and deduplication** — Validates input records, deduplicates URLs while preserving department associations, and reports malformed/missing input records.
- **Checkpointing and resumability** — Maintains extraction checkpoint and run log files so interrupted runs can resume safely.
- **Extraction reporting** — Produces CSV logs, checkpoint state, and combination/validation report artifacts for extraction runs.

**Scope note:** The current extractor collects course-page information and section navigation links. It does **not** visit and extract the contents of individual section pages such as Syllabus, Readings, Lectures, Assignments, or Exams.

### B. MIT OCW Website

**Location:** [`mit_website/`](./mit_website/)

The website is a React + TypeScript frontend for exploring the extracted MIT OCW course catalogue.

**Implemented capabilities:**

- **Course catalogue** — Loads a local master JSON dataset containing 2,554 course records.
- **Local JSON dataset loading** — Fetches course data from `public/data/mit_ocw_courses.json` at runtime.
- **Search** — Uses FlexSearch for candidate retrieval and a custom BM25 ranking implementation for relevance scoring.
- **Deterministic local search** — Search runs locally in the browser against the loaded dataset; ranking is deterministic for the same dataset/query.
- **Course discovery** — Search results view with match percentage, matched terms, and course summaries.
- **Course detail views** — Hash-based course detail route showing extracted description/topics/skills/syllabus fields when present, plus the complete extracted raw course record.
- **No external search/LLM dependency** — The website does not use an LLM, embeddings, or an external search API for search.

## Project Architecture

### Directory Structure

```text
MIT_OCW-Course-Explorer/
├── LICENSE                            # MIT licence for the code in this repository
├── README.md                          # Parent project documentation (this file)
├── mit_extractor/                     # Python/Playwright extraction pipeline
│   ├── README.md
│   ├── extract_mit_course_urls.py     # URL collection helper (HTML -> URL catalogue)
│   ├── mit_ocw_link_extractor.py      # Course-page extractor (v2.1)
│   ├── clean_descriptions.py          # Repairs descriptions saved twice by older runs
│   ├── mit_course_urls/               # Validated URL collection input
│   │   ├── all_courses.json
│   │   ├── all_course_urls.txt
│   │   ├── extraction_summary.json
│   │   ├── departments/               # 38 department JSON files
│   │   └── validation/
│   │       ├── validation_report.json
│   │       ├── validation_report.txt
│   │       └── url_consistency_report.csv
│   ├── raw/                           # Raw department HTML inputs
│   ├── raw_courses/                   # Created when the extractor runs
│   ├── checkpoints/                   # Created when the extractor runs
│   ├── logs/                          # Created when the extractor runs
│   └── mit_course_data/               # Extraction outputs
│       ├── course_data/               # Individual extracted course JSON files
│       ├── mit_ocw_courses.json       # Combined extracted dataset
│       ├── combination_report.json    # Dataset combination/validation report
│       ├── extraction_checkpoint.json
│       └── extraction_log.csv
└── mit_website/                       # React + TypeScript course explorer
    ├── README.md
    ├── package.json
    ├── package-lock.json
    ├── index.html
    ├── vite.config.ts
    ├── tsconfig.json
    ├── tsconfig.app.json
    ├── tsconfig.node.json
    ├── eslint.config.js
    ├── public/
    │   ├── data/
    │   │   └── mit_ocw_courses.json   # Master dataset used by website
    │   ├── favicon.svg
    │   └── icons.svg
    └── src/
        ├── App.tsx
        ├── main.tsx
        ├── index.css
        ├── assets/
        └── lib/
            └── courseSearch.ts        # FlexSearch + custom BM25 search logic
```

### Data Flow

```text
MIT OpenCourseWare
      ↓
Course URL Collection
      ↓
MIT Extractor
      ↓
Individual Course JSON Files
      ↓
Master Catalogue Generation
      ↓
mit_ocw_courses.json
      ↓
React Website
      ↓
FlexSearch + BM25
      ↓
Course Search Results and Details
```

## Dataset Information

The dataset figures below are based on the current master dataset files in this repository (`mit_extractor/mit_course_data/combination_report.json` and `mit_website/public/data/mit_ocw_courses.json`).

| Field | Value |
|---|---:|
| Source | [MIT OpenCourseWare](https://ocw.mit.edu/) |
| Schema version | 2.1 |
| Total course records | 2,554 |
| Successfully parsed records | 2,554 |
| Invalid records / invalid files | 0 |
| Duplicate source URLs / duplicate records | 0 |
| Unique course identifiers | 2,417 |
| Partially extracted records | 3 |

**Notes:**

- **Cross-listed courses are preserved as separate records** in the dataset where they appear as separate course records/URLs.
- The master dataset used by the website is located at: [`mit_website/public/data/mit_ocw_courses.json`](./mit_website/public/data/mit_ocw_courses.json).
- The extractor also produces a combined dataset at [`mit_extractor/mit_course_data/mit_ocw_courses.json`](./mit_extractor/mit_course_data/mit_ocw_courses.json) during extraction/combination workflows.
- “Partially extracted records” refers to records whose extraction status is `partial` (course page loaded, but some expected fields/navigation may be missing).

## Installation and Execution

### Extractor

**Location:** [`mit_extractor/`](./mit_extractor/)  
**Detailed documentation:** [`mit_extractor/README.md`](./mit_extractor/README.md)

#### Dependencies

- Python 3.10+ recommended (the extractor uses modern type syntax such as `list[str]` and `str | None`).
- `playwright` Python package.
- Playwright Chromium browser (`python3 -m playwright install chromium`).

#### Environment setup (Windows, PowerShell)

```powershell
cd mit_extractor
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install playwright
python -m playwright install chromium
```

Then use `python` instead of `python3` in the commands below.

#### Environment setup (Ubuntu/Linux)

```bash
cd mit_extractor
python3 -m venv .venv            # optional if you do not want to use an existing .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install playwright
python3 -m playwright install chromium
```

#### Extraction workflow

The extractor reads a validated course URL catalogue (default: `mit_course_urls/all_courses.json`) and writes output to `mit_course_data/` by default.

Common commands (run from `mit_extractor/` with the environment activated):

```bash
# Extract all courses from the default input
python3 mit_ocw_link_extractor.py

# Test run: first 5 courses
python3 mit_ocw_link_extractor.py --limit 5

# Test run: first 10 courses
python3 mit_ocw_link_extractor.py --limit 10

# Visible browser mode
python3 mit_ocw_link_extractor.py --limit 5 --show-browser

# Resume after interruption (default behavior; rerun same command)
python3 mit_ocw_link_extractor.py

# Retry failed URLs only
python3 mit_ocw_link_extractor.py --retry-failed

# Force re-extraction (use intentionally)
python3 mit_ocw_link_extractor.py --force

# Custom input/output
python3 mit_ocw_link_extractor.py --input mit_course_urls/all_courses.json --output-dir mit_course_data
```

#### Dataset-generation command

The course-page extractor writes the combined dataset as part of its run to:

```text
mit_course_data/mit_ocw_courses.json
```

Use the extractor command (full run) to generate/regenerate extraction outputs, including the combined dataset:

```bash
cd mit_extractor
source .venv/bin/activate
python3 mit_ocw_link_extractor.py
```

For a controlled test before a full run:

```bash
cd mit_extractor
source .venv/bin/activate
python3 mit_ocw_link_extractor.py --limit 5
```

> The extractor does not start a full 2,554-course extraction automatically unless you run it. Use `--limit` for controlled testing.

### Website

**Location:** [`mit_website/`](./mit_website/)  
**Detailed documentation:** [`mit_website/README.md`](./mit_website/README.md)

#### Development

```bash
cd mit_website
npm install
npm run dev
```

#### Production build

```bash
npm run build
```

#### Additional available scripts (from `package.json`)

```bash
npm run lint
npm run preview
```

## Technology Stack

The table below reflects technologies actually present in project files/configuration.

| Area | Technology | Evidence / Notes |
|---|---|---|
| Extraction | Python | `mit_extractor/mit_ocw_link_extractor.py`, `extract_mit_course_urls.py` |
| Browser automation | Playwright (Python) + Chromium | Used by extractor; install via `pip install playwright` and `playwright install chromium` |
| Frontend framework | React 19 | `mit_website/package.json` (`react`, `react-dom`) |
| Language (frontend) | TypeScript | `mit_website/package.json`, `tsconfig*.json` |
| Build tool / dev server | Vite 8 | `mit_website/package.json`, `vite.config.ts` |
| Search retrieval | FlexSearch | `mit_website/package.json`, `src/lib/courseSearch.ts` |
| Ranking | Custom BM25 implementation | `src/lib/courseSearch.ts` (`calculateBM25`, field weights, IDF/BM25 scoring) |
| Data format | JSON | Course catalogues, per-course records, master dataset |
| Linting (website) | ESLint, typescript-eslint, React hooks/refresh plugins | `mit_website/package.json`, `eslint.config.js` |

## Known Issues

- **Resource types in older records:** in about 1,700 of the 2,554 records,
  `course_information.learning_resource_types` holds one joined string
  (for example `"Exams Instructor Insights Lecture Notes"`) instead of one entry per type.
  The extractor now reads each type separately (checked on live course pages),
  but the saved records have not been re-extracted yet. To fix them, run
  `python3 mit_ocw_link_extractor.py --force`, which takes a long time for all courses.
- **Descriptions:** older runs saved the description twice ("…Show more … Show less").
  The extractor now reads the full text, and `mit_extractor/clean_descriptions.py` repaired the saved records.
  A few records still end with `…` because only the shortened text had been saved.

## Licensing and Attribution

**Code:** the code in this repository is released under the [MIT License](./LICENSE).
The MIT licence does not cover MIT OpenCourseWare content or the dataset derived from it; see below.

MIT OpenCourseWare is the source of the educational course information used by this project.

- **Source:** [MIT OpenCourseWare](https://ocw.mit.edu/)
- **Attribution:** Course content and metadata originate from MIT OpenCourseWare. This repository contains extraction tooling and a local explorer interface built around that material.

**Important:** Do not assume that all collected material is freely redistributable without restriction. Before redistributing course content, descriptions, media, or derived datasets, review the applicable MIT OpenCourseWare license/terms and attribution requirements and ensure compliance.

## Future Development

The following items are **possible future improvements** (not all are implemented in the current repository):

- **Better course filtering** — Planned enhancement (e.g., by level, semester, department, or resource type).
- **Department-based browsing** — Planned enhancement for structured navigation across departments.
- **More advanced course discovery** — Planned enhancement (e.g., richer ranking signals, facets, or recommendations).
- **Improved course detail pages** — Planned enhancement for clearer section/resource presentation.
- **Learning resource navigation** — Planned enhancement; current extractor does not extract full section-page contents.
- **Additional educational resource integrations** — Planned enhancement; would require careful validation, attribution, and licensing review.

## MIT OCW Course JSON Schema

This section is the reference contract for the MIT OCW course JSON data structure used by this project. It is based on inspection of the actual `mit_website/public/data/mit_ocw_courses.json` dataset (2,554 records), including cross-listed and partially extracted records.

A formal machine-readable schema is provided at [`mit_course_schema.json`](./mit_course_schema.json) using **JSON Schema Draft 2020-12**. The formal schema reflects the observed data contract, including optional empty arrays and `"NA"` conventions, and does not modify existing course records.

### Scope and Validation

| Check | Result |
|---|---|
| Records inspected/validated | 2,554 |
| Top-level fields discovered | 14 |
| Nested object/array structures discovered | `course_information`, `sidebar`, `sidebar.text_blocks[]`, `sidebar.links[]`, `section_navigation[]`, `page_headings` |
| Schema validation (Draft 2020-12) against `mit_website/public/data/mit_ocw_courses.json` | **0 errors** |
| Key structure variation across records | None observed at top-level or nested object key sets; values/content vary |

### Field Presence and Value Conventions

- **Consistently present top-level fields (all 2,554 records):** `schema_version`, `source`, `source_url`, `final_url`, `extracted_at`, `http_status`, `extraction_status`, `page_error`, `warnings`, `catalogue_departments`, `course_information`, `sidebar`, `section_navigation`, `page_headings`.
- **Consistently present nested fields:** all documented `course_information.*`, `sidebar.text_blocks[]`, `sidebar.links[]`, and `section_navigation[]` keys listed below.
- **`"NA"` meaning:** a string placeholder used when a value is not available/found. Observed in `course_information.course_number` (2 records), `course_information.semester` (2), `course_information.year` (2), `course_information.level` (58), and `page_error` (2,554).
- **Empty string `""`:** not observed in the current dataset scan; missing text values are generally represented as `"NA"` or omitted by array emptiness.
- **Empty arrays `[]`:** valid and common for optional/absent list data (e.g., `cross_listed_numbers`, `instructors`, `topics`, `warnings`, `section_navigation`).
- **Missing fields:** no missing top-level or nested object keys were observed in the 2,554-record scan. Consumers should still handle missing/empty values defensively because extraction is best-effort and future records may vary.
- **Optional vs. required:** structurally required in current records (keys present), but semantically optional/nullable-in-effect through `"NA"` or empty arrays.

### Extraction-Related Fields

| Field | Type | Meaning |
|---|---|---|
| `extraction_status` | string enum | `success` (2,551), `partial` (3) in current dataset. The extractor code also supports `failed_to_load` and `retired_or_not_found`. |
| `page_error` | string | Error detail for load/evaluation failures; `"NA"` when no error was recorded. |
| `warnings` | array[string] | Non-fatal extraction warnings. Observed warnings include `instructors not found` (1,786), `no sidebar container found; used all course-scoped links on page` (69), `section navigation not found` (3), `course_number not found` (2), `topics not found` (1). |
| `http_status` | string | HTTP response status as string; currently `"200"` in all 2,554 records. |
| `extracted_at` | string datetime | Extraction timestamp for traceability. |

### Cross-Listed Course Representation

Cross-listed courses are represented in two complementary ways:

- **`catalogue_departments` (array[string])** — Preserves all department associations from the validated input catalogue. For cross-listed courses, this contains multiple department identifiers/names as provided by the catalogue.
- **`course_information.cross_listed_numbers` (array[string])** — Additional course numbers detected from the course page banner/header (e.g., `["2.907", "15.371"]` when primary `course_number` is `"10.807"`).
- **`course_information.departments` (array[string])** — Merged department list; includes catalogue departments and may also include webpage-detected department names. It may contain both catalogue-style and human-readable department names.

Cross-listed records remain separate course records when they have distinct course URLs/records.

### Compact Field Reference

| Field | Data Type | Description | Example |
|---|---|---|---|
| `schema_version` | `string` | Record schema version. In current dataset: "2.1". | `"2.1"` |
| `source` | `string` | Data source name. | `"MIT OpenCourseWare"` |
| `source_url` | `string (URI)` | Canonical source URL for the course record. | `"https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/"` |
| `final_url` | `string (URI)` | Final URL observed after page load. | `"https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/"` |
| `extracted_at` | `string (ISO 8601 datetime)` | Timestamp when the course record was extracted. | `"2026-11-21T17:26:27.121287+05:30"` |
| `http_status` | `string` | HTTP status code as string; "NA" when unavailable. | `"200"` |
| `extraction_status` | `string (enum)` | Extraction outcome: success, partial, failed_to_load, retired_or_not_found. | `"success"` |
| `page_error` | `string` | Page/load/evaluation error, or "NA" when no error. | `"NA"` |
| `warnings` | `array[string]` | Non-fatal extraction warnings; empty array if none. | `["instructors not found"]` |
| `catalogue_departments` | `array[string]` | Department associations preserved from validated input catalogue; may contain multiple entries for cross-listed courses. | `["Civil_and_Environmental_ENgineering"]` |
| `course_information` | `object` | Extracted/merged course metadata object. | `{"title": "...", ...}` |
| `course_information.title` | `string` | Course title, or "NA" if missing. | `"Introduction to Computers and Engineering Problem Solving"` |
| `course_information.course_number` | `string` | Primary course number, or "NA" if missing. | `"1.00"` |
| `course_information.cross_listed_numbers` | `array[string]` | Additional cross-listed course numbers; empty if none. | `["2.907", "15.371"]` |
| `course_information.semester` | `string` | Term/semester, or "NA" if missing. | `"Spring"` |
| `course_information.year` | `string` | Year as string, or "NA" if missing. | `"2012"` |
| `course_information.level` | `string` | Level(s): Undergraduate, Graduate, or comma-separated combination; "NA" if missing. | `"Undergraduate, Graduate"` |
| `course_information.description` | `string` | Course description text, or "NA" if missing. | `"This course presents..."` |
| `course_information.instructors` | `array[string]` | Instructor names; empty if not found. | `["Dr. George Kocur"]` |
| `course_information.departments` | `array[string]` | Merged departments (catalogue + webpage-detected where present). | `["Civil_and_Environmental_ENgineering", "Civil and Environmental Engineering"]` |
| `course_information.topics` | `array[string]` | Course topics; empty if not found. | `["Engineering", "Computer Science"]` |
| `course_information.learning_resource_types` | `array[string]` | OCW learning resource types; empty if not found. | `["Exams", "Lecture Notes"]` |
| `sidebar` | `object` | Sidebar extraction container. | `{"text_blocks": [...], "links": [...]}` |
| `sidebar.text_blocks` | `array[object]` | Sidebar text blocks; empty if no sidebar text extracted. | `[{"selector":"nav.course-nav","text":"Syllabus \| ..."}]` |
| `sidebar.text_blocks[].selector` | `string` | Selector/descriptor for the sidebar element. | `"nav.course-nav"` |
| `sidebar.text_blocks[].text` | `string` | Sidebar text with items joined by " \| ". | `"Syllabus \| Instructor Insights \| ..."` |
| `sidebar.links` | `array[object]` | Sidebar course-scoped links; mirrors section_navigation in current records. | `[{"title":"Syllabus","url":"..."}]` |
| `sidebar.links[].title` | `string` | Visible link title. | `"Syllabus"` |
| `sidebar.links[].url` | `string (URI)` | Absolute section URL. | `"https://ocw.mit.edu/courses/.../pages/syllabus/"` |
| `section_navigation` | `array[object]` | Course-scoped section navigation links; calendar excluded; empty if none found. | `[{"title":"Syllabus","url":"..."}]` |
| `section_navigation[].title` | `string` | Visible section link title. | `"Syllabus"` |
| `section_navigation[].url` | `string (URI)` | Absolute section URL. | `"https://ocw.mit.edu/courses/.../pages/syllabus/"` |
| `page_headings` | `array[string]` | Deduplicated h1-h4 headings; calendar excluded. | `["Course Info", "Instructors"]` |

### Complete Representative JSON Example

The following example is an actual record from the dataset (schema v2.1), selected as a representative complete course record:

```json
{
  "schema_version": "2.1",
  "source": "MIT OpenCourseWare",
  "source_url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/",
  "final_url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/",
  "extracted_at": "2026-11-21T17:26:27.121287+05:30",
  "http_status": "200",
  "extraction_status": "success",
  "page_error": "NA",
  "warnings": [],
  "catalogue_departments": [
    "Civil_and_Environmental_ENgineering"
  ],
  "course_information": {
    "title": "Introduction to Computers and Engineering Problem Solving",
    "course_number": "1.00",
    "cross_listed_numbers": [],
    "semester": "Spring",
    "year": "2012",
    "level": "Undergraduate, Graduate",
    "description": "This course presents the fundamentals of object-oriented software design and development, computational methods and sensing for engineering, and scientific and managerial applications. It cover topics, including design of classes, inheritance, graphical user interfaces, numerical methods, streams, threads, sensors, and …Show more This course presents the fundamentals of object-oriented software design and development, computational methods and sensing for engineering, and scientific and managerial applications. It cover topics, including design of classes, inheritance, graphical user interfaces, numerical methods, streams, threads, sensors, and data structures. Students use Java® programming language to complete weekly software assignments. How is 1.00 different from other intro programming courses offered at MIT? 1.00 is a first course in programming. It assumes no prior experience, and it focuses on the use of computation to solve problems in engineering, science and management. The audience for 1.00 is non-computer science majors. 1.00 does not focus on writing compilers or parsers or computing tools where the computer is the system; it focuses on engineering problems where the computer is part of the system, or is used to model a physical or logical system. 1.00 teaches the Java programming language, and it focuses on the design and development of object-oriented software for technical problems. 1.00 is taught in an active learning style. Lecture segments alternating with laboratory exercises are used in every class to allow students to put concepts into practice immediately; this teaching style generates questions and feedback, and allows the teaching staff and students to interact when concepts are first introduced to ensure that core ideas are understood. Like many MIT classes, 1.00 has weekly assignments, which are programs based on actual engineering, science or management applications. The weekly assignments build on the class material from the previous week, and require students to put the concepts taught in the small in-class labs into a larger program that uses multiple elements of Java together. Show less",
    "instructors": [
      "Dr. George Kocur",
      "Dr. Christopher Cassa",
      "Prof. Marta C. Gonzalez"
    ],
    "departments": [
      "Civil_and_Environmental_ENgineering",
      "Civil and Environmental Engineering"
    ],
    "topics": [
      "Engineering",
      "Computer Science",
      "Programming Languages",
      "Software Design and Engineering",
      "Systems Engineering",
      "Computational Science and Engineering"
    ],
    "learning_resource_types": [
      "Exams Instructor Insights Lecture Notes Programming Assignments with Examples"
    ]
  },
  "sidebar": {
    "text_blocks": [
      {
        "selector": "nav.course-nav",
        "text": "Syllabus | Instructor Insights | Readings | Lecture Notes | Recitations | Assignments | Exams | Tools"
      }
    ],
    "links": [
      {
        "title": "Syllabus",
        "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/syllabus/"
      },
      {
        "title": "Instructor Insights",
        "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/instructor-insights/"
      },
      {
        "title": "Readings",
        "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/readings/"
      },
      {
        "title": "Lecture Notes",
        "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/lecture-notes/"
      },
      {
        "title": "Recitations",
        "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/recitations/"
      },
      {
        "title": "Assignments",
        "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/assignments/"
      },
      {
        "title": "Exams",
        "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/exams/"
      },
      {
        "title": "Tools",
        "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/tools/"
      }
    ]
  },
  "section_navigation": [
    {
      "title": "Syllabus",
      "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/syllabus/"
    },
    {
      "title": "Instructor Insights",
      "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/instructor-insights/"
    },
    {
      "title": "Readings",
      "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/readings/"
    },
    {
      "title": "Lecture Notes",
      "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/lecture-notes/"
    },
    {
      "title": "Recitations",
      "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/recitations/"
    },
    {
      "title": "Assignments",
      "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/assignments/"
    },
    {
      "title": "Exams",
      "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/exams/"
    },
    {
      "title": "Tools",
      "url": "https://ocw.mit.edu/courses/1-00-introduction-to-computers-and-engineering-problem-solving-spring-2012/pages/tools/"
    }
  ],
  "page_headings": [
    "Browse Course Material",
    "Course Info",
    "Instructors",
    "Departments",
    "As Taught In",
    "Level",
    "Topics",
    "Learning Resource Types",
    "Introduction to Computers and Engineering Problem Solving",
    "Course Description",
    "You are leaving MIT OpenCourseWare"
  ]
}
```

### Record Variations Observed

- **Cross-listed record example:** `15-371-innovation-teams-fall-2024` has `catalogue_departments` with 3 entries, `course_information.cross_listed_numbers` with `["2.907","15.371"]`, and `course_information.departments` containing both catalogue and webpage-detected names.
- **Partial record example:** `7-00-covid-19-sars-cov-2-and-the-pandemic-fall-2020` has `extraction_status: "partial"`, `warnings` including `section navigation not found`, empty `section_navigation`/`sidebar.links`, and empty `instructors`/`learning_resource_types`.
- **Value variations:** `course_information.level` may be `"NA"` (58 records), `course_information.course_number/semester/year` may be `"NA"` (2 records each), arrays may be empty, and `page_error` is `"NA"` in all current records.

## Subproject Documentation

- [MIT Course Extractor README](./mit_extractor/README.md)
- [MIT OCW Website README](./mit_website/README.md)
