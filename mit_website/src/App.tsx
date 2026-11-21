import { useEffect, useState } from "react";
import {
  CourseSearchEngine,
  loadCourses,
} from "./lib/courseSearch";
import type { Course, SearchResult } from "./lib/courseSearch";

export default function App() {
  const [engine, setEngine] = useState<CourseSearchEngine | null>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    loadCourses()
      .then((courses) => {
        setEngine(new CourseSearchEngine(courses));
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const openFromHash = () => {
      if (!engine) return;

      const match = window.location.hash.match(/^#\/courses\/(.+)$/);

      if (!match) {
        setSelectedCourse(null);
        return;
      }

      const id = decodeURIComponent(match[1]);
      setSelectedCourse(engine.getCourseById(id) ?? null);
    };

    openFromHash();
    window.addEventListener("hashchange", openFromHash);

    return () => window.removeEventListener("hashchange", openFromHash);
  }, [engine]);

  function handleSearch(value: string) {
    setQuery(value);

    if (!engine || !value.trim()) {
      setResults([]);
      return;
    }

    setResults(engine.search(value, 30));
  }

  function openCourse(course: Course) {
    window.location.hash = `/courses/${encodeURIComponent(course.id)}`;
  }

  function goBack() {
    window.location.hash = "";
  }

  if (loading) {
    return <div className="center">Loading MIT course catalogue...</div>;
  }

  if (error) {
    return (
      <div className="center error">
        <h2>Unable to load courses</h2>
        <p>{error}</p>
        <p>
          Ensure your file exists at <code>public/data/courses.json</code>.
        </p>
      </div>
    );
  }

  if (!engine) return null;

  if (selectedCourse) {
    return (
      <main className="page">
        <button className="back-button" onClick={goBack}>
          ← Back to search
        </button>

        <section className="detail-card">
          <span className="course-code">
            {selectedCourse.code || "MIT OpenCourseWare"}
          </span>

          <h1>{selectedCourse.title}</h1>

          <p className="course-url">
            {selectedCourse.url && (
              <a href={selectedCourse.url} target="_blank" rel="noreferrer">
                Open original MIT course page ↗
              </a>
            )}
          </p>

          <DetailSection title="Description" value={selectedCourse.description} />
          <DetailSection title="Topics" value={selectedCourse.topics} />
          <DetailSection title="Skills" value={selectedCourse.skills} />
          <DetailSection title="Syllabus" value={selectedCourse.syllabus} />

          <h2>Complete extracted course data</h2>
          <pre className="json-view">
            {JSON.stringify(selectedCourse.raw, null, 2)}
          </pre>
        </section>
      </main>
    );
  }

  return (
    <main className="page">
      <header className="header">
        <div className="brand">MIT OCW</div>
        <span className="catalogue-count">
          {engine.getTotalCourses().toLocaleString()} courses indexed
        </span>
      </header>

      <section className="hero">
        <p className="eyebrow">MIT OPENCOURSEWARE EXPLORER</p>

        <h1>Discover courses.<br />Explore knowledge.</h1>

        <p className="subtitle">
          Search across the MIT course catalogue using fast local search.
        </p>

        <div className="search-box">
          <span>⌕</span>
          <input
            value={query}
            onChange={(event) => handleSearch(event.target.value)}
            placeholder="Search machine learning, mathematics, engineering..."
            autoFocus
          />

          {query && (
            <button onClick={() => handleSearch("")}>Clear</button>
          )}
        </div>

        <p className="search-hint">
          Try: Machine Learning · Artificial Intelligence · Mathematics
        </p>
      </section>

      <section className="results-section">
        <div className="results-heading">
          <h2>{query.trim() ? "Search results" : "Explore the catalogue"}</h2>
          {query.trim() && <span>{results.length} results shown</span>}
        </div>

        {!query.trim() && (
          <div className="empty-state">
            <div className="empty-icon">⌕</div>
            <h3>What would you like to learn?</h3>
            <p>Enter a subject, topic, skill or course code to begin.</p>
          </div>
        )}

        {query.trim() && results.length === 0 && (
          <div className="empty-state">
            <h3>No matching courses found</h3>
            <p>Try another keyword or a broader search.</p>
          </div>
        )}

        <div className="course-list">
          {results.map((result, index) => (
            <article
              className="course-card"
              key={result.course.id}
              onClick={() => openCourse(result.course)}
              tabIndex={0}
              onKeyDown={(event) => {
                if (event.key === "Enter") openCourse(result.course);
              }}
            >
              <div className="rank">{index + 1}</div>

              <div className="course-content">
                <div className="course-code">
                  {result.course.code || "MIT COURSE"}
                </div>

                <h3>{result.course.title}</h3>

                <p>
                  {result.course.description.slice(0, 180) ||
                    result.course.topics.slice(0, 180) ||
                    "Explore this MIT OpenCourseWare course."}
                </p>

                <div className="matched-terms">
                  {result.matchedTerms.slice(0, 5).map((term) => (
                    <span key={term}>{term}</span>
                  ))}
                </div>
              </div>

              <div className="match">
                <strong>{result.matchPercent}%</strong>
                <span>Match score</span>
                <div className="match-bar">
                  <div style={{ width: `${result.matchPercent}%` }} />
                </div>
              </div>
            </article>
          ))}
        </div>
      </section>

      <footer>
        Local search · FlexSearch retrieval · BM25 relevance ranking
      </footer>
    </main>
  );
}

function DetailSection({
  title,
  value,
}: {
  title: string;
  value: string;
}) {
  if (!value.trim()) return null;

  return (
    <section className="detail-section">
      <h2>{title}</h2>
      <p>{value}</p>
    </section>
  );
}