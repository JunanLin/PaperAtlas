import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUpRight, Download, LoaderCircle, Newspaper, SlidersHorizontal } from "lucide-react";
import { dateLabel, get } from "./library";
import { post } from "./Preferences";
import "./digest.css";

type Item = {
  title: string;
  authors?: string[];
  source: string;
  url: string;
  tier: string;
  hits: string[];
  summary: string;
};
type Limits = Record<string, number>;
type Edition = {
  history: Record<string, string>;
  selected: string;
  limits: Limits;
  data: null | {
    date: string;
    items: Item[];
    errors: string[];
    total?: number;
  };
};

export function useDailyDiscovery() {
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [latest, setLatest] = useState(0);
  const check = useCallback(async (manual = false) => {
    if (manual) {
      setBusy(true);
      setNotice("");
    }
    try {
      const result = await post<{ error: string; retry: string } | null>(
        "/daily?manual=" + manual,
        {},
      );
      if (!result) return;
      setNotice(
        [
          result.error,
          result.retry && "Retrying around " + result.retry + ".",
          result.error && !result.retry && "Try fetching again later.",
        ]
          .filter(Boolean)
          .join(" "),
      );
      if (!result.error) {
        if (manual) setLatest((n) => n + 1);
        setVersion((n) => n + 1);
      }
    } catch (e) {
      if (manual) setNotice(e instanceof Error ? e.message : "Could not fetch papers.");
    } finally {
      if (manual) setBusy(false);
    }
  }, []);
  useEffect(() => {
    const tick = () => {
      if (!document.hidden) void check();
    };
    tick();
    const timer = window.setInterval(tick, 60000);
    return () => window.clearInterval(timer);
  }, [check]);
  return { check, busy, version, notice, latest };
}

function Recommendation({ item }: { item: Item }) {
  const [allAuthors, setAllAuthors] = useState(false);
  const authors = item.authors ?? [];
  const [full, setFull] = useState(false);
  const long = item.summary.length > 580;
  return (
    <article>
      <div className="match">
        <strong>{item.tier}</strong>
        <span>{item.source}</span>
        {item.hits.length > 0 && <span>{item.hits.join(", ")}</span>}
      </div>
      <h2>
        {item.url ? (
          <a href={item.url} target="_blank" rel="noopener noreferrer">
            {item.title} <ArrowUpRight />
          </a>
        ) : (
          item.title
        )}
      </h2>
      <div className="digestAuthors">
        {authors.length
          ? authors.slice(0, allAuthors ? authors.length : 10).join(" · ")
          : "Authors unavailable in this feed"}
        {authors.length > 10 && (
          <>
            {" "}
            <button aria-expanded={allAuthors} onClick={() => setAllAuthors(!allAuthors)}>
              {allAuthors ? "Show first 10" : `Show all ${authors.length} authors`}
            </button>
          </>
        )}
      </div>
      <p>
        {long && !full ? item.summary.slice(0, 580).replace(/\s+\S*$/, "") + "…" : item.summary}
        {long && (
          <>
            {" "}
            <button aria-expanded={full} onClick={() => setFull(!full)}>
              {full ? "Show less" : "Full abstract"}
            </button>
          </>
        )}
      </p>
    </article>
  );
}

export default function Digest({
  feed,
  edit,
}: {
  feed: ReturnType<typeof useDailyDiscovery>;
  edit: () => void;
}) {
  const [edition, setEdition] = useState("");
  const [view, setView] = useState<Edition>();
  const [limits, setLimits] = useState<Limits>();
  const [error, setError] = useState("");
  const [saveError, setSaveError] = useState("");
  const queue = useRef(Promise.resolve(true));
  const scroll = useRef<HTMLElement>(null);
  useEffect(() => {
    setEdition("");
  }, [feed.latest]);
  useEffect(() => {
    const c = new AbortController();
    setError("");
    get<Edition>("/api/preferences/digest?edition=" + encodeURIComponent(edition), c.signal)
      .then((result) => {
        setView(result);
        setLimits((prev) => prev ?? result.limits);
      })
      .catch(() => {
        if (!c.signal.aborted)
          setError("Could not open this digest. Check the local server and refresh.");
      });
    return () => c.abort();
  }, [edition, feed.version]);
  useEffect(() => {
    scroll.current?.scrollTo(0, 0);
  }, [view?.selected, feed.latest]);
  function change(key: string, value: number) {
    const next = { ...limits, [key]: value };
    setLimits(next);
    queue.current = queue.current.then(async () => {
      try {
        await post("/limits", next);
        setSaveError("");
        return true;
      } catch {
        setSaveError("Could not save limits. Finish any active job and edit the limits again.");
        return false;
      }
    });
  }
  const data = view?.data;
  return (
    <main className="digest" ref={scroll}>
      <div className="digestWrap">
        <div className="digestHead">
          <div>
            <h1>Daily digest</h1>
            <p>arXiv and bioRxiv papers ranked locally against your interests.</p>
          </div>
          <button
            disabled={feed.busy || !view}
            onClick={async () => {
              if (await queue.current) await feed.check(true);
            }}
          >
            {feed.busy ? <LoaderCircle className="spin" /> : <Download />}
            {feed.busy ? "Fetching papers…" : "Fetch new papers"}
          </button>
        </div>
        <div className="digestLayout">
          <section className="digestControls" aria-label="Digest settings">
            <label>
              Digest history
              <select
                value={view?.selected || ""}
                disabled={Object.keys(view?.history || {}).length < 2}
                onChange={(e) => setEdition(e.target.value)}
              >
                {view?.selected ? (
                  Object.entries(view.history).map(([key, label]) => (
                    <option value={key} key={key}>
                      {label}
                    </option>
                  ))
                ) : (
                  <option>No saved digests</option>
                )}
              </select>
            </label>
            <fieldset disabled={feed.busy}>
              <legend>Next fetch limits</legend>
              {limits &&
                Object.entries(limits).map(([key, n]) => (
                  <label key={key}>
                    {key}
                    <input
                      type="number"
                      min="0"
                      max="100"
                      value={n}
                      onFocus={(e) => e.target.select()}
                      onChange={(e) => {
                        const value = Number(e.target.value);
                        if (Number.isInteger(value) && value >= 0 && value <= 100)
                          change(key, value);
                      }}
                    />
                  </label>
                ))}
            </fieldset>
            {saveError && <div role="alert">{saveError}</div>}
            <button onClick={edit}>
              <SlidersHorizontal />
              Edit interests
            </button>
          </section>
          <section className="recommendations" aria-label="Recommendations">
            {error && <div role="alert">{error}</div>}
            {feed.notice && <div role="status">{feed.notice}</div>}
            {!view && !error && "Opening digest…"}
            {view && !data && (
              <div className="digestEmpty">
                <Newspaper />
                <h2>No saved digests yet</h2>
                <p>
                  Fetch new papers to see matches here, or enable daily downloads in Preferences.
                  Your PDFs stay local.
                </p>
              </div>
            )}
            {data && (
              <>
                <div className="digestDate">
                  <h2>{dateLabel(data.date)}</h2>
                  <span>
                    {data.items.length}{" "}
                    {data.items.length === 1 ? "recommendation" : "recommendations"}
                    {data.total != null && " from " + data.total.toLocaleString() + " entries"}
                  </span>
                </div>
                {data.errors?.length > 0 && (
                  <div role="status">
                    Feed issues when this digest was fetched on {dateLabel(data.date)}.{" "}
                    {data.errors.join(" · ")}
                  </div>
                )}
                {!data.items.length && (
                  <p>
                    No new papers matched. Check your interests and limits before fetching again.
                  </p>
                )}
                {data.items.map((item, i) => (
                  <Recommendation key={view.selected + item.url + i + feed.latest} item={item} />
                ))}
              </>
            )}
          </section>
        </div>
      </div>
    </main>
  );
}
