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

const MIN_PREFIX_LENGTH = 3;
const MIN_FUZZY_LENGTH = 4;
const MAX_FUZZY_DISTANCE_SHORT = 1;
const MAX_FUZZY_DISTANCE_LONG = 2;
const PREFIX_SCORE_FACTOR = 0.85;
const FUZZY_SCORE_FACTOR = 0.65;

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

type QueryTerm = {
  raw: string;
  expanded: string[];
};

function levenshtein(a: string, b: string): number {
  if (a === b) return 0;
  if (a.length === 0) return b.length;
  if (b.length === 0) return a.length;
  if (Math.abs(a.length - b.length) > MAX_FUZZY_DISTANCE_LONG) {
    return MAX_FUZZY_DISTANCE_LONG + 1;
  }

  const prev = new Array<number>(b.length + 1);
  const curr = new Array<number>(b.length + 1);
  for (let j = 0; j <= b.length; j += 1) prev[j] = j;

  for (let i = 1; i <= a.length; i += 1) {
    curr[0] = i;
    let rowMin = curr[0];
    const ac = a.charCodeAt(i - 1);
    for (let j = 1; j <= b.length; j += 1) {
      const cost = ac === b.charCodeAt(j - 1) ? 0 : 1;
      const val = Math.min(
        prev[j] + 1,
        curr[j - 1] + 1,
        prev[j - 1] + cost,
      );
      curr[j] = val;
      if (val < rowMin) rowMin = val;
    }
    if (rowMin > MAX_FUZZY_DISTANCE_LONG) return MAX_FUZZY_DISTANCE_LONG + 1;
    for (let j = 0; j <= b.length; j += 1) prev[j] = curr[j];
  }

  return prev[b.length];
}

function maxFuzzyDistance(term: string): number {
  return term.length >= 7 ? MAX_FUZZY_DISTANCE_LONG : MAX_FUZZY_DISTANCE_SHORT;
}

function expandRawTerm(term: string): string[] {
  const expanded = [term];
  const synonyms = SYNONYMS[term];
  if (synonyms) expanded.push(...synonyms);
  return [...new Set(expanded)].filter((w) => w.length > 1 && !STOP_WORDS.has(w));
}

function buildQueryTerms(query: string): QueryTerm[] {
  const original = tokenize(query);
  return original.map((raw) => ({ raw, expanded: expandRawTerm(raw) }));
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

  private vocabulary: Set<string>;

  private vocabularyByLength: Map<number, string[]>;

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

    this.vocabulary = new Set();
    this.vocabularyByLength = new Map();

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
        const text = cleanText(fields[field]);
        tokens[field] = tokenize(text);

        if (text) {
          this.indexes[field].add(course.id, text);
        }

        this.averageLength[field] += tokens[field].length;

        const uniqueTokens = new Set(tokens[field]);

        for (const token of uniqueTokens) {
          const current =
            this.documentFrequency[field].get(token) ?? 0;

          this.documentFrequency[field].set(token, current + 1);
          this.vocabulary.add(token);
        }
      }

      this.tokenized.set(course.id, tokens);
    }

    for (const field of FIELDS) {
      this.averageLength[field] =
        total > 0 ? this.averageLength[field] / total : 0;
    }

    for (const token of this.vocabulary) {
      const len = token.length;
      const bucket = this.vocabularyByLength.get(len) ?? [];
      bucket.push(token);
      this.vocabularyByLength.set(len, bucket);
    }

    for (const bucket of this.vocabularyByLength.values()) {
      bucket.sort();
    }
  }

  private resolveFuzzyTerm(raw: string): string[] {
    if (raw.length < MIN_FUZZY_LENGTH) return [];

    const maxDist = maxFuzzyDistance(raw);
    const minLen = Math.max(MIN_FUZZY_LENGTH, raw.length - maxDist);
    const maxLen = raw.length + maxDist;
    let bestDist = maxDist + 1;
    const matches: Array<{ token: string; dist: number }> = [];

    for (let len = minLen; len <= maxLen; len += 1) {
      const bucket = this.vocabularyByLength.get(len);
      if (!bucket) continue;
      for (const token of bucket) {
        if (token === raw) return [];
        if (token.startsWith(raw) || raw.startsWith(token)) continue;
        const dist = levenshtein(raw, token);
        if (dist <= maxDist) {
          matches.push({ token, dist });
          if (dist < bestDist) bestDist = dist;
        }
      }
    }

    return matches
      .filter((m) => m.dist === bestDist)
      .sort((a, b) => a.token.localeCompare(b.token))
      .slice(0, 5)
      .map((m) => m.token);
  }

  private resolveQueryMatches(queryTerms: QueryTerm[]): Map<string, Map<string, number>> {
    const matches = new Map<string, Map<string, number>>();

    for (const term of queryTerms) {
      const termMatches = new Map<string, number>();

      for (const expanded of term.expanded) {
        if (this.vocabulary.has(expanded)) {
          termMatches.set(expanded, Math.max(termMatches.get(expanded) ?? 0, 1));
        }
      }

      if (term.raw.length >= MIN_PREFIX_LENGTH) {
        const minLen = Math.max(term.raw.length, MIN_PREFIX_LENGTH);
        const maxLen = term.raw.length + 12;
        for (let len = minLen; len <= maxLen; len += 1) {
          const bucket = this.vocabularyByLength.get(len);
          if (!bucket) continue;
          for (const token of bucket) {
            if (token.startsWith(term.raw) && token !== term.raw) {
              termMatches.set(token, Math.max(termMatches.get(token) ?? 0, PREFIX_SCORE_FACTOR));
            }
          }
        }
      }

      if (!this.vocabulary.has(term.raw)) {
        const fuzzy = this.resolveFuzzyTerm(term.raw);
        for (const token of fuzzy) {
          termMatches.set(token, Math.max(termMatches.get(token) ?? 0, FUZZY_SCORE_FACTOR));
        }
      }

      matches.set(term.raw, termMatches);
    }

    return matches;
  }

  private retrieveCandidates(
    queryTerms: QueryTerm[],
    queryMatches: Map<string, Map<string, number>>,
  ): Set<string> {
    const candidates = new Set<string>();

    for (const term of queryTerms) {
      const matchMap = queryMatches.get(term.raw);
      if (!matchMap) continue;
      for (const matchedToken of matchMap.keys()) {
        for (const field of FIELDS) {
          const hits = this.indexes[field].search(
            matchedToken,
            MAX_CANDIDATES,
          ) as Array<string | number>;

          for (const hit of hits) {
            candidates.add(String(hit));
          }
        }
      }
    }

    return candidates;
  }

  private calculateBM25(
    courseId: string,
    queryTerms: QueryTerm[],
    queryMatches: Map<string, Map<string, number>>,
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
        const matchMap = queryMatches.get(term.raw);
        if (!matchMap || matchMap.size === 0) continue;

        let bestTermScore = 0;
        let bestToken = "";

        for (const [matchedToken, factor] of matchMap) {
          const tf = counts.get(matchedToken) ?? 0;
          if (tf === 0) continue;

          const df =
            this.documentFrequency[field].get(matchedToken) ?? 0;

          const idf = Math.log(
            1 + (N - df + 0.5) / (df + 0.5),
          );

          const denominator =
            tf + K1 * (1 - B + B * (length / average));

          const termScore =
            idf * ((tf * (K1 + 1)) / denominator) * factor;

          if (termScore > bestTermScore) {
            bestTermScore = termScore;
            bestToken = matchedToken;
          }
        }

        if (bestTermScore > 0) {
          totalScore += FIELD_WEIGHTS[field] * bestTermScore;
          matchedTerms.add(bestToken || term.raw);
        }
      }
    }

    return {
      score: totalScore,
      matchedTerms: [...matchedTerms].sort(),
    };
  }

  search(query: string, limit = 20): SearchResult[] {
    const queryTerms = buildQueryTerms(query);

    if (queryTerms.length === 0) return [];

    const queryMatches = this.resolveQueryMatches(queryTerms);
    const hasAnyMatch = [...queryMatches.values()].some((m) => m.size > 0);
    if (!hasAnyMatch) return [];

    const candidates = this.retrieveCandidates(queryTerms, queryMatches);

    const courseMap = new Map(
      this.courses.map((course) => [course.id, course]),
    );

    const results: SearchResult[] = [];

    for (const id of candidates) {
      const course = courseMap.get(id);

      if (!course) continue;

      const result = this.calculateBM25(id, queryTerms, queryMatches);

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