import { useGeneration } from "./Generation";
import { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowDownWideNarrow,
  Bookmark,
  BookOpenCheck,
  ChevronDown,
  Database,
  LibraryBig,
  Network,
  Newspaper,
  RefreshCw,
  Search,
  SlidersHorizontal,
  X,
  Maximize,
  Settings,
} from "lucide-react";
import logo from "../../docs/assets/logo.svg";
import { dateLabel, get, type Library, type Paper } from "./library";
import CitationMap from "./CitationMap";
import Preferences, { post } from "./Preferences";
import Digest, { useDailyDiscovery } from "./Digest";
import Reader from "./Reader";
import "@fontsource-variable/inter";
import "@fontsource-variable/source-serif-4";
import "./style.css";
import "./map.css";

function App() {
  const [library, setLibrary] = useState<Library>();
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setBusy(true);
    setError(false);
    get<Library>("/api/library", controller.signal)
      .then(setLibrary)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [refresh]);
  return library ? (
    <Workspace
      key={library.profile}
      library={library}
      refresh={() => setRefresh((n) => n + 1)}
      busy={busy}
      error={error}
    />
  ) : (
    <main className="empty">
      {error ? (
        <>
          Unable to load the library. Check the local server.
          <button onClick={() => setRefresh((n) => n + 1)}>Retry</button>
        </>
      ) : (
        "Opening your library…"
      )}
    </main>
  );
}

function SyncDatabase({ disabled, refresh }: { disabled: boolean; refresh: () => void }) {
  const [syncing, setSyncing] = useState(false);
  const [notice, setNotice] = useState<{ message: string; error: boolean }>();
  useEffect(() => {
    if (!notice || notice.error) return;
    const timer = window.setTimeout(() => setNotice(undefined), 5000);
    return () => window.clearTimeout(timer);
  }, [notice]);
  async function sync() {
    setSyncing(true);
    setNotice(undefined);
    try {
      const result = await post<{ message: string }>("/sync", {});
      refresh();
      setNotice({ message: result.message, error: false });
    } catch (e) {
      setNotice({
        error: true,
        message: e instanceof Error ? e.message : "Could not sync the local database.",
      });
    } finally {
      setSyncing(false);
    }
  }
  return (
    <>
      <button
        className="icon"
        aria-label="Sync local database"
        data-tip="Sync local database"
        disabled={disabled || syncing}
        onClick={sync}
      >
        <RefreshCw className={syncing ? "spin" : ""} />
      </button>
      {(syncing || notice) && (
        <div className="syncNotice" role={notice?.error ? "alert" : "status"}>
          {syncing ? "Scanning for PDFs…" : notice?.message}
          {!syncing && (
            <button aria-label="Dismiss sync message" onClick={() => setNotice(undefined)}>
              <X />
            </button>
          )}
        </div>
      )}
    </>
  );
}

function Workspace({
  library,
  refresh,
  busy,
  error,
}: {
  library: Library;
  refresh: () => void;
  busy: boolean;
  error: boolean;
}) {
  const { papers, profile } = library;
  const generation = useGeneration(refresh);
  const storage = "paperatlas:" + profile + ":";
  const [saved, setSaved] = useState<string[]>(() =>
    JSON.parse(localStorage.getItem(storage + "saved") || "[]"),
  );
  const [savedOnly, setSavedOnly] = useState(false);
  const [active, setActive] = useState(
    () => localStorage.getItem(storage + "selected") || library.selected,
  );
  const [query, setQuery] = useState("");
  const [topic, setTopic] = useState("");
  const [collection, setCollection] = useState("");
  const [status, setStatus] = useState("");
  const [sort, setSort] = useState("Newest first");
  const [filters, setFilters] = useState(false);
  const [preferences, setPreferences] = useState<"model" | "discovery">();
  const [digest, setDigest] = useState(false);
  const feed = useDailyDiscovery();
  const [mapping, setMapping] = useState(false);
  const [exclude, setExclude] = useState(false);
  const [panelSize, setPanelSize] = useState({ width: 0, height: 0 });
  const [mapped, setMapped] = useState("");
  const [mode, setMode] = useState(0);
  const [focus, setFocus] = useState(false);
  const [reading, setReading] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const initial = useRef(true);
  const countFilters = [topic, collection, status].filter(Boolean).length;
  function clear() {
    setQuery("");
    setTopic("");
    setCollection("");
    setStatus("");
  }
  const options = useMemo(
    () => ({
      topics: [...new Set(papers.flatMap((p) => p.topics))].sort(),
      collections: [...new Set(papers.flatMap((p) => p.collections))].sort(),
    }),
    [papers],
  );
  const visible = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    return papers
      .filter((p) => {
        if (mapping && exclude && p.reviewSignal) return false;
        if (savedOnly && !saved.includes(p.id)) return false;
        if (topic && !p.topics.includes(topic)) return false;
        if (collection && !p.collections.includes(collection)) return false;
        if (status && (status === "Reviewed") !== p.review) return false;
        if (!words.length) return true;
        const text = [p.title, p.author, p.first, p.doi, p.abstract, p.keywords, ...p.topics]
          .join(" ")
          .toLowerCase();
        return words.every((w) => text.includes(w));
      })
      .sort((a, b) =>
        sort === "Author"
          ? a.author.localeCompare(b.author)
          : sort === "Title"
            ? a.title.localeCompare(b.title)
            : sort === "Oldest first"
              ? a.first.localeCompare(b.first)
              : b.first.localeCompare(a.first),
      );
  }, [papers, query, topic, collection, status, savedOnly, saved, sort, mapping, exclude]);
  const paper = mapping
    ? visible.find((p) => p.id === mapped)
    : visible.find((p) => p.id === active) || visible[0];
  function select(id: string) {
    setMapped(id);
    setActive(id);
    setReading(true);
    localStorage.setItem(storage + "selected", id);
  }
  function jump(id: string) {
    if (!papers.some((p) => p.id === id)) return;
    if (!visible.some((p) => p.id === id)) {
      clear();
      setSavedOnly(false);
      if (mapping) setExclude(false);
    }
    select(id);
  }
  function toggle(id: string) {
    const next = saved.includes(id) ? saved.filter((k) => k !== id) : [...saved, id];
    setSaved(next);
    localStorage.setItem(storage + "saved", JSON.stringify(next));
  }
  useEffect(() => {
    const row = list.current?.querySelector('[aria-current="true"]');
    if (!row) return;
    row.scrollIntoView({ block: initial.current ? "start" : "nearest" });
    initial.current = false;
  }, [paper?.id, sort, topic, collection, status, query, savedOnly, focus, reading, filters]);
  useEffect(() => {
    if (digest) return;
    function keys(e: KeyboardEvent) {
      if (document.querySelector("dialog[open]")) return;
      if (e.key === "/" && e.target !== input.current && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        setFocus(false);
        setReading(false);
        requestAnimationFrame(() => input.current?.focus());
      }
      if (e.key === "Enter" && e.target === input.current && (paper || visible.length)) {
        input.current?.blur();
        select((paper || visible[0]).id);
      }
      if (e.key === "Escape") {
        if (e.target === input.current) {
          setQuery("");
          input.current?.blur();
        } else if (mapping && paper) {
          setMapped("");
        } else if (focus) setFocus(false);
        else setReading(false);
      }
    }
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  }, [focus, paper, visible, mapping, digest]);
  function view(saved: boolean) {
    setDigest(false);
    if (saved !== savedOnly) clear();
    setMapping(false);
    setSavedOnly(saved);
    setFocus(false);
    setReading(false);
  }
  return (
    <div className="app">
      <header>
        <div className="brand">
          <img src={logo} alt="" />
          <div>
            Noetic<small>Explore knowledge. Connect ideas. Create discoveries.</small>
          </div>
        </div>
        <nav aria-label="Library views">
          <button aria-pressed={!digest && !savedOnly && !mapping} onClick={() => view(false)}>
            <LibraryBig />
            Library
          </button>
          <button
            aria-pressed={mapping}
            onClick={() => {
              setDigest(false);
              setMapping(true);
              setSavedOnly(false);
              setReading(true);
              setFocus(false);
              setMapped(mapping ? mapped : "");
            }}
          >
            <Network />
            Citation map
          </button>
          <button
            aria-pressed={digest}
            onClick={() => {
              setMapping(false);
              setSavedOnly(false);
              setDigest(true);
            }}
          >
            <Newspaper />
            Daily digest
          </button>
          <button aria-pressed={savedOnly} onClick={() => view(true)}>
            <Bookmark />
            Saved
          </button>
        </nav>
        <div className="profile">
          <Database />
          {profile.replace(/^PaperAtlas(?= Dev$|$)/, "Noetic")}
        </div>
        <SyncDatabase disabled={busy || generation.running} refresh={refresh} />
        <button
          className="icon"
          aria-label="Preferences"
          data-tip="Settings"
          onClick={() => setPreferences("model")}
        >
          <Settings />
        </button>
      </header>
      {preferences && (
        <Preferences
          discovery={preferences === "discovery"}
          close={() => setPreferences(undefined)}
          refresh={() => {
            refresh();
            feed.check();
          }}
        />
      )}
      {generation.notice}
      {generation.dialog(visible)}
      {error && (
        <div role="alert">Couldn’t refresh the library. Showing the last loaded papers.</div>
      )}
      {digest ? (
        <Digest feed={feed} edit={() => setPreferences("discovery")} />
      ) : (
        <main
          className={
            (mapping && paper ? "withPanel " : "") +
            (focus ? "focus " : "") +
            (reading && (mapping || paper) ? "reading" : "")
          }
        >
          <aside aria-label="Paper library">
            <div className="tools">
              <div className="line">
                <h1>{savedOnly ? "Saved papers" : "All papers"}</h1>
                <span className="count" aria-live="polite">
                  {visible.length}
                </span>
                <button
                  className={"filter " + (countFilters || filters ? "active" : "")}
                  aria-expanded={filters}
                  onClick={() => setFilters(!filters)}
                >
                  <SlidersHorizontal />
                  Filters{countFilters ? " · " + countFilters : ""}
                </button>
              </div>
              <div className="search">
                <Search />
                <input
                  ref={input}
                  type="text"
                  aria-label="Search papers"
                  placeholder={mapping && paper ? "Search papers…" : "Search papers, authors, DOI…"}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
                {query ? (
                  <button className="icon" aria-label="Clear search" onClick={() => setQuery("")}>
                    <X />
                  </button>
                ) : (
                  <kbd>/</kbd>
                )}
              </div>
              {filters && (
                <div className="filters">
                  <label>
                    Theme
                    <select value={topic} onChange={(e) => setTopic(e.target.value)}>
                      <option value="">All themes</option>
                      {options.topics.map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Collection
                    <select value={collection} onChange={(e) => setCollection(e.target.value)}>
                      <option value="">All collections</option>
                      {options.collections.map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </label>
                </div>
              )}
              <div className="line sort">
                <label>
                  <ArrowDownWideNarrow />
                  {sort}
                  <ChevronDown />
                  <select
                    aria-label="Sort papers"
                    value={sort}
                    onChange={(e) => setSort(e.target.value)}
                  >
                    {["Newest first", "Oldest first", "Author", "Title"].map((v) => (
                      <option key={v}>{v}</option>
                    ))}
                  </select>
                </label>
                <label>
                  {status || "All statuses"}
                  <ChevronDown />
                  <select
                    aria-label="Review status"
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                  >
                    <option value="">All statuses</option>
                    <option>Reviewed</option>
                    <option>Unreviewed</option>
                  </select>
                </label>
              </div>
              {countFilters > 0 && (
                <button className="reset" onClick={clear}>
                  <X />
                  Clear filters
                </button>
              )}
            </div>
            <div
              className="results"
              ref={list}
              onKeyDown={(e) => {
                if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
                e.preventDefault();
                const next =
                  visible[(paper ? visible.indexOf(paper) : -1) + (e.key === "ArrowDown" ? 1 : -1)];
                if (next) {
                  select(next.id);
                  requestAnimationFrame(() =>
                    list.current?.querySelector<HTMLButtonElement>("[aria-current=true]")?.focus(),
                  );
                }
              }}
            >
              {visible.map((p) => (
                <Row
                  key={p.id}
                  p={p}
                  selected={p === paper}
                  saved={saved.includes(p.id)}
                  select={select}
                  toggle={toggle}
                />
              ))}
              {!visible.length && (
                <div className="empty">
                  {!papers.length ? (
                    "No papers indexed. Choose a source in Preferences and select Save & sync."
                  ) : query || countFilters ? (
                    <>
                      No matching papers.
                      <button className="reset" onClick={clear}>
                        Clear search and filters
                      </button>
                    </>
                  ) : (
                    "Use the bookmark beside a paper to save it in this browser."
                  )}
                </div>
              )}
            </div>
          </aside>
          {mapping ? (
            <>
              {" "}
              <CitationMap
                papers={visible}
                source={papers}
                selected={paper?.id || ""}
                select={(id) => (id ? select(id) : setMapped(""))}
                open={(id) => {
                  setMapping(false);
                  setFocus(false);
                  select(id);
                }}
                mode={mode}
                setMode={setMode}
                exclude={exclude}
                setExclude={setExclude}
                focus={focus}
                toggleList={() => {
                  if (matchMedia("(max-width:940px)").matches) setReading(false);
                  else setFocus(!focus);
                }}
              />
              {paper && (
                <section
                  className="mapPaper"
                  aria-label="Selected paper"
                  style={
                    {
                      "--panel-width": panelSize.width ? panelSize.width + "px" : undefined,
                      "--panel-height": panelSize.height ? panelSize.height + "px" : undefined,
                    } as React.CSSProperties
                  }
                >
                  <PanelDivider
                    resize={(key, n) => setPanelSize((prev) => ({ ...prev, [key]: n }))}
                  />
                  <div className="mapPaperHead">
                    <b>Paper details</b>
                    <button
                      className="paperTitle"
                      onClick={() => {
                        setMapping(false);
                        setFocus(false);
                        select(paper.id);
                      }}
                    >
                      <Maximize />
                      Open reader
                    </button>
                    <button className="icon" aria-label="Close paper" onClick={() => setMapped("")}>
                      <X />
                    </button>
                  </div>
                  <Reader
                    key={paper.id}
                    paper={paper}
                    papers={visible}
                    jump={jump}
                    panel
                    focus={false}
                    toggleFocus={() => setFocus(false)}
                    back={() => setMapped("")}
                    generate={() => generation.plan(paper)}
                    running={generation.running}
                  />
                </section>
              )}
            </>
          ) : paper ? (
            <Reader
              generate={() => generation.plan(paper)}
              running={generation.running}
              key={paper.id}
              paper={paper}
              papers={papers}
              jump={jump}
              focus={focus}
              toggleFocus={() => setFocus(!focus)}
              back={() => setReading(false)}
            />
          ) : (
            <div className="empty">
              <LibraryBig />
              Select a paper to start reading.
            </div>
          )}
        </main>
      )}
    </div>
  );
}

function PanelDivider({ resize }: { resize: (key: "height" | "width", n: number) => void }) {
  const [stacked, setStacked] = useState(() => matchMedia("(max-width:730px)").matches);
  useEffect(() => {
    const query = matchMedia("(max-width:730px)");
    const update = () => setStacked(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  const key = stacked ? "height" : "width";
  return (
    <div
      role="separator"
      aria-label="Resize paper panel"
      aria-orientation={stacked ? "horizontal" : "vertical"}
      tabIndex={0}
      className="panelDivider"
      onPointerDown={(e) => {
        if (e.button === 0) {
          e.preventDefault();
          e.currentTarget.setPointerCapture(e.pointerId);
        }
      }}
      onPointerMove={(e) => {
        if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
        const r = e.currentTarget.parentElement!.getBoundingClientRect();
        resize(key, Math.max(1, stacked ? r.bottom - e.clientY : r.right - e.clientX));
      }}
      onDoubleClick={() => resize(key, 0)}
      onKeyDown={(e) => {
        const dir =
          e.key === (stacked ? "ArrowUp" : "ArrowLeft")
            ? 1
            : e.key === (stacked ? "ArrowDown" : "ArrowRight")
              ? -1
              : 0;
        if (dir) {
          e.preventDefault();
          resize(key, e.currentTarget.parentElement!.getBoundingClientRect()[key] + dir * 24);
        }
      }}
    />
  );
}

function Row({
  p,
  selected,
  saved,
  select,
  toggle,
}: {
  p: Paper;
  selected: boolean;
  saved: boolean;
  select: (id: string) => void;
  toggle: (id: string) => void;
}) {
  return (
    <div className={"row " + (selected ? "chosen" : "")}>
      <button className="record" aria-current={selected} onClick={() => select(p.id)}>
        <span className="byline">
          {p.author}
          <span>·</span>
          {dateLabel(p.first)}
          {p.review && (
            <span className="reviewed" aria-label={p.draft ? "Draft" : "Reviewed"}>
              <BookOpenCheck />
              {p.draft ? "Draft" : "Reviewed"}
            </span>
          )}
        </span>
        <span className="title">{p.title}</span>
      </button>
      <button
        aria-label={(saved ? "Unsave " : "Save ") + p.title}
        aria-pressed={saved}
        className="bookmark icon"
        onClick={() => toggle(p.id)}
      >
        <Bookmark fill={saved ? "currentColor" : "none"} />
      </button>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
