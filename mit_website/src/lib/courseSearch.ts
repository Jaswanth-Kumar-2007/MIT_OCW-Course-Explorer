import { Index } from "flexsearch";

export type Course = {
  id: string;
  title: string;
  code: string;
  url: string;
  topics: string;
  skills: string;
  description: string;
  syllabus: string;
  raw: Record<string, unknown>;
};

export type SearchResult = {
  course: Course;
  score: number;
  matchPercent: number;
  matchedTerms: string[];
};

const FIELD_WEIGHTS = {
  code: 8,
  title: 3,
  topics: 3,
  skills: 2,
  description: 2,
  syllabus: 1,
} as const;

type Field = keyof typeof FIELD_WEIGHTS;

const K1 = 1.5;
const B = 0.75;
const MAX_CANDIDATES = 500;

const STOP_WORDS = new Set([
  "a", "an", "the", "is", "are", "of", "in", "on", "for",
  "to", "and", "or", "with", "by", "from", "at", "course",
  "courses", "introduction", "about", "learn", "learning",
]);

const SYNONYMS: Record<string, string[]> = {
  ml: ["machine", "learning"],
  ai: ["artificial", "intelligence"],
  nlp: ["natural", "language", "processing"],
  dl: ["deep", "learning"],
  cs: ["computer", "science"],
};

const FIELDS: Field[] = [
  "code",
  "title",
  "topics",
  "skills",
  "description",
  "syllabus",
];

const NA_VALUES = new Set(["na", "n/a", "none", "null", "undefined"]);

function isMissing(value: unknown): boolean {
  if (value === null || value === undefined) return true;
  if (typeof value === "string") {
    const trimmed = value.trim();
    return trimmed.length === 0 || NA_VALUES.has(trimmed.toLowerCase());
  }
  if (Array.isArray(value)) return value.length === 0 || value.every(isMissing);
  if (typeof value === "object") {
    const entries = Object.values(value as Record<string, unknown>);
    return entries.length === 0 || entries.every(isMissing);
  }
  return false;
}

function cleanText(value: unknown): string {
  if (isMissing(value)) return "";

  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    const text = String(value).trim();
    return NA_VALUES.has(text.toLowerCase()) ? "" : text;
  }

  if (Array.isArray(value)) {
    const parts = value
      .map(cleanText)
      .map((part) => part.trim())
      .filter((part) => part.length > 0);
    return parts.join(" ");
  }

  if (typeof value === "object") {
    const parts = Object.values(value as Record<string, unknown>)
      .map(cleanText)
      .map((part) => part.trim())
      .filter((part) => part.length > 0);
    return parts.join(" ");
  }

  return "";
}

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;
}

function tokenize(value: string): string[] {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9.+#\s-]/g, " ")
    .split(/\s+/)
    .map((word) => word.trim())
    .filter((word) => word.length > 1 && !STOP_WORDS.has(word));
}

function expandQuery(query: string): string[] {
  const original = tokenize(query);
  const expanded = [...original];

  for (const word of original) {
    const synonyms = SYNONYMS[word];
    if (synonyms) expanded.push(...synonyms);
  }

  return [...new Set(expanded)];
}

function getFirst(
  objects: Array<Record<string, unknown> | undefined>,
  keys: string[],
): unknown {
  for (const object of objects) {
    if (!object) continue;
    for (const key of keys) {
      const value = object[key];
      if (!isMissing(value)) return value;
    }
  }
  return undefined;
}

function slugFromUrl(url: string): string {
  const cleaned = url.trim().replace(/\/+$/, "");
  const parts = cleaned.split("/").filter(Boolean);
  return parts[parts.length - 1] ?? "";
}

function createCourse(raw: Record<string, unknown>): Course {
  const courseInfo = asRecord(raw.course_information) ?? asRecord(raw.course_info) ?? {};
  const sections = asRecord(raw.sections) ?? {};

  const title = cleanText(
    getFirst([raw, courseInfo], ["title", "course_title", "name", "course_name"]),
  );

  const code = cleanText(
    getFirst([raw, courseInfo], ["course_number", "course_code", "code", "number"]),
  );

  const url = cleanText(
    getFirst([raw], ["source_url", "final_url", "url", "course_url"]),
  );

  const slug = slugFromUrl(url);
  const id = cleanText(
    getFirst([raw, courseInfo], ["course_id", "id", "slug"]) || slug || code || title,
  );

  const topics = cleanText(
    getFirst([raw, courseInfo], ["topics", "subject", "keywords", "topics_covered"]),
  );

  const skills = cleanText(
    getFirst([raw, courseInfo], [
      "skills",
      "learning_outcomes",
      "objectives",
      "learning_resource_types",
    ]),
  );

  const description = cleanText(
    getFirst([raw, courseInfo], ["description", "course_description", "overview"]),
  );

  const syllabus = cleanText(
    getFirst([raw, sections], ["syllabus", "Syllabus"]),
  );

  return {
    id,
    title: title || code || "Untitled course",
    code,
    url,
    topics,
    skills,
    description,
    syllabus,
    raw,
  };
}

function extractCourses(data: unknown): Record<string, unknown>[] {
  if (Array.isArray(data)) {
    return data.filter((item): item is Record<string, unknown> => !!item && typeof item === "object");
  }

  const obj = asRecord(data);
  if (!obj) {
    throw new Error("Invalid courses.json: expected an array or an object.");
  }

  const candidates = [obj.courses, obj.records, obj.data];
  for (const candidate of candidates) {
    if (Array.isArray(candidate)) {
      return candidate.filter((item): item is Record<string, unknown> => !!item && typeof item === "object");
    }
  }

  throw new Error(
    "Invalid courses.json: expected an array or an object containing courses or records.",
  );
}

export async function loadCourses(): Promise<Course[]> {
  const response = await fetch("/data/mit_ocw_courses.json");

  if (!response.ok) {
    throw new Error(
      `Could not load courses.json (${response.status}). Check public/data/courses.json.`,
    );
  }

  const data: unknown = await response.json();
  const records = extractCourses(data);

  const seen = new Set<string>();

  return records
    .map((record) => createCourse(record))
    .filter((course) => {
      if (!course.id || seen.has(course.id)) return false;
      seen.add(course.id);
      return true;
    })
    .sort((a, b) => a.id.localeCompare(b.id));
}

export class CourseSearchEngine {
  private courses: Course[];

  private indexes: Record<Field, InstanceType<typeof Index>>;

  private tokenized: Map<string, Record<Field, string[]>>;

  private documentFrequency: Record<Field, Map<string, number>>;

  private averageLength: Record<Field, number>;

  constructor(courses: Course[]) {
    this.courses = courses;

    this.indexes = {
      code: new Index({ tokenize: "forward" }),
      title: new Index({ tokenize: "forward" }),
      topics: new Index({ tokenize: "forward" }),
      skills: new Index({ tokenize: "forward" }),
      description: new Index({ tokenize: "forward" }),
      syllabus: new Index({ tokenize: "forward" }),
    };

    this.tokenized = new Map();

    this.documentFrequency = {
      code: new Map(),
      title: new Map(),
      topics: new Map(),
      skills: new Map(),
      description: new Map(),
      syllabus: new Map(),
    };

    this.averageLength = {
      code: 0,
      title: 0,
      topics: 0,
      skills: 0,
      description: 0,
      syllabus: 0,
    };

    this.buildIndex();
  }

  private buildIndex(): void {
    const total = this.courses.length;

    for (const course of this.courses) {
      const fields: Record<Field, string> = {
        code: course.code,
        title: course.title,
        topics: course.topics,
        skills: course.skills,
        description: course.description,
        syllabus: course.syllabus,
      };

      const tokens = {} as Record<Field, string[]>;

      for (const field of FIELDS) {
        tokens[field] = tokenize(fields[field]);

        this.indexes[field].add(course.id, fields[field]);

        this.averageLength[field] += tokens[field].length;

        const uniqueTokens = new Set(tokens[field]);

        for (const token of uniqueTokens) {
          const current =
            this.documentFrequency[field].get(token) ?? 0;

          this.documentFrequency[field].set(token, current + 1);
        }
      }

      this.tokenized.set(course.id, tokens);
    }

    for (const field of FIELDS) {
      this.averageLength[field] =
        total > 0 ? this.averageLength[field] / total : 0;
    }
  }

  private retrieveCandidates(
    queryTerms: string[],
  ): Set<string> {
    const candidates = new Set<string>();

    for (const term of queryTerms) {
      for (const field of FIELDS) {
        const hits = this.indexes[field].search(
          term,
          MAX_CANDIDATES,
        ) as Array<string | number>;

        for (const hit of hits) {
          candidates.add(String(hit));
        }
      }
    }

    return candidates;
  }

  private calculateBM25(
    courseId: string,
    queryTerms: string[],
  ): { score: number; matchedTerms: string[] } {
    const fields = this.tokenized.get(courseId);

    if (!fields) return { score: 0, matchedTerms: [] };

    let totalScore = 0;
    const matchedTerms = new Set<string>();

    const N = this.courses.length;

    for (const field of FIELDS) {
      const tokens = fields[field];
      const length = tokens.length;

      if (length === 0) continue;

      const average = this.averageLength[field] || 1;
      const counts = new Map<string, number>();

      for (const token of tokens) {
        counts.set(token, (counts.get(token) ?? 0) + 1);
      }

      for (const term of queryTerms) {
        const tf = counts.get(term) ?? 0;

        if (tf === 0) continue;

        matchedTerms.add(term);

        const df =
          this.documentFrequency[field].get(term) ?? 0;

        const idf = Math.log(
          1 + (N - df + 0.5) / (df + 0.5),
        );

        const denominator =
          tf + K1 * (1 - B + B * (length / average));

        const termScore =
          idf * ((tf * (K1 + 1)) / denominator);

        totalScore += FIELD_WEIGHTS[field] * termScore;
      }
    }

    return {
      score: totalScore,
      matchedTerms: [...matchedTerms].sort(),
    };
  }

  search(query: string, limit = 20): SearchResult[] {
    const queryTerms = expandQuery(query);

    if (queryTerms.length === 0) return [];

    const candidates = this.retrieveCandidates(queryTerms);

    const courseMap = new Map(
      this.courses.map((course) => [course.id, course]),
    );

    const results: SearchResult[] = [];

    for (const id of candidates) {
      const course = courseMap.get(id);

      if (!course) continue;

      const result = this.calculateBM25(id, queryTerms);

      if (result.score <= 0) continue;

      results.push({
        course,
        score: result.score,
        matchPercent: 0,
        matchedTerms: result.matchedTerms,
      });
    }

    results.sort((a, b) => {
      if (b.score !== a.score) return b.score - a.score;

      const creditA = Number(a.course.raw.credits) || Infinity;
      const creditB = Number(b.course.raw.credits) || Infinity;

      if (creditA !== creditB) return creditA - creditB;

      return a.course.id.localeCompare(b.course.id);
    });

    const maxScore = results[0]?.score ?? 0;

    for (const result of results) {
      result.matchPercent =
        maxScore > 0
          ? Math.round((result.score / maxScore) * 100)
          : 0;
    }

    return results.slice(0, limit);
  }

  getCourseById(id: string): Course | undefined {
    return this.courses.find((course) => course.id === id);
  }

  getTotalCourses(): number {
    return this.courses.length;
  }
}