import { useEffect, useState, useRef } from "react";
import { CheckCircle2, LoaderCircle, RefreshCw, X } from "lucide-react";
import { get, type Paper } from "./library";
import "./generation.css";

type Options = {
  model: string;
  models: string[];
  destination: string;
  stored: boolean;
  papers: Record<
    string,
    { review: string; slides: string; focus: string; previous: string; reusable: boolean }
  >;
};
type Job = {
  id: string;
  running: boolean;
  stopping: boolean;
  message: string;
  total: number;
  results: { key: string; title: string; status: string }[];
};
const url = "/api/generation";
async function submit<T = Job>(path: string, body: unknown) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-PaperAtlas-Generation": "confirmed" },
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok)
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Unable to start generation. Check the selected papers.",
    );
  return result as T;
}

export function useGeneration(refresh: () => void) {
  const [job, setJob] = useState<Job>();
  const [offline, setOffline] = useState(false);
  const [planning, setPlanning] = useState<Paper>();
  const refreshRef = useRef(refresh);
  refreshRef.current = refresh;
  useEffect(() => {
    if (job && !job.running) return;
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      try {
        const next = await get<Job>(url, controller.signal);
        if (controller.signal.aborted) return;
        setOffline(false);
        if (next.id && next.id !== sessionStorage.getItem("lastGeneration")) setJob(next);
        else if (!next.id && job?.running) setJob(undefined);
        if (!next.running) {
          if (job?.running) refreshRef.current();
          return;
        }
      } catch {
        if (controller.signal.aborted) return;
        setOffline(true);
      }
      timer = window.setTimeout(poll, 1200);
    }
    poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [job?.running, job?.id]);
  const saved = job?.results.filter((r) => r.status.startsWith("Saved")).length ?? 0;
  const notice = job?.id ? (
    <div className="generationStatus" role="status">
      {job.running ? (
        <>
          <LoaderCircle className="spin" />
          <span>{offline ? "Reconnecting…" : job.message}</span>
          <button
            disabled={job.stopping}
            onClick={() =>
              submit(url + "/" + job.id + "/stop", {})
                .then((next) => {
                  setJob(next);
                  if (!next.running) refresh();
                })
                .catch(() => setOffline(true))
            }
          >
            {job.stopping ? "Stopping…" : "Stop after this paper"}
          </button>
        </>
      ) : (
        <>
          {saved === job.total && <CheckCircle2 />}
          <span>
            Saved {saved} of {job.total} ·{" "}
            {job.message ||
              job.results.find((r) => r.status !== "Saved")?.status ||
              (saved === job.total ? "Generation complete" : "Stopped")}
          </span>
          <details>
            <summary>Results</summary>
            <div>
              {job.results.map((r) => (
                <p key={r.key}>
                  <b>{r.title}</b> · {r.status}
                </p>
              ))}
              {job.total > job.results.length && (
                <p>{job.total - job.results.length} not started</p>
              )}
            </div>
          </details>
          <button
            aria-label="Dismiss results"
            onClick={() => {
              sessionStorage.setItem("lastGeneration", job.id);
              setJob(undefined);
            }}
          >
            <X />
          </button>
        </>
      )}
    </div>
  ) : null;
  return {
    notice,
    running: !!job?.running,
    plan: setPlanning,
    dialog: (papers: Paper[]) =>
      planning ? (
        <Planner
          paper={planning}
          papers={papers}
          close={() => setPlanning(undefined)}
          started={setJob}
        />
      ) : null,
  };
}

function Planner({
  paper,
  papers,
  close,
  started,
}: {
  paper: Paper;
  papers: Paper[];
  close: () => void;
  started: (job: Job) => void;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const [options, setOptions] = useState<Options>();
  const [ids, setIds] = useState([paper.id]);
  const [reuse, setReuse] = useState(true);
  const [published, setPublished] = useState(false);
  const [remember, setRemember] = useState(false);
  const [runModel, setRunModel] = useState("");
  const [fetching, setFetching] = useState(false);
  const [token, setToken] = useState("");
  const [focus, setFocus] = useState<string>();
  const [review, setReview] = useState<string>();
  const [slides, setSlides] = useState<string>();
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    modal.current!.showModal();
    get<Options>(url + "/options", controller.signal)
      .then(setOptions)
      .catch(() => setError("Unable to load generation settings."));
    return () => controller.abort();
  }, []);
  const available = ids.filter((id) => options?.papers[id]?.reusable);
  const reused = reuse ? available : [];
  const full = ids.length - reused.length;
  const previous = papers.filter((p) => ids.includes(p.id) && (p.review || p.slides)).length;
  const rows = papers.filter((p) =>
    [p.title, p.author, options?.papers[p.id]?.previous]
      .join(" ")
      .toLowerCase()
      .includes(filter.toLowerCase()),
  );
  const preview = options?.papers[ids[0] || paper.id];
  const changed = focus !== undefined || slides !== undefined || (full > 0 && review !== undefined);
  async function fetchModels() {
    if (!options || fetching || pending) return;
    setFetching(true);
    setError("");
    try {
      const { models } = await submit<{ models: string[] }>(url + "/models", {
        model: options.model,
        destination: options.destination,
        token,
      });
      setOptions({ ...options, models });
      if (runModel && !models.includes(runModel)) {
        setRunModel("");
        setError("The selected model is no longer available. The default model is selected.");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not fetch models.");
    } finally {
      setFetching(false);
    }
  }
  async function run() {
    if (!options || pending || fetching) return;
    setPending(true);
    setError("");
    try {
      const job = await submit(url, {
        ids,
        reuse: reused,
        model: options.model,
        run_model: runModel || undefined,
        destination: options.destination,
        token,
        focus,
        review_prompt: full ? review : undefined,
        slide_prompt: slides,
        published,
        remember: changed && remember,
      });
      started(job);
      close();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start generation.");
      setPending(false);
    }
  }
  return (
    <dialog
      className="planner"
      aria-label="Generate review and slides"
      ref={modal}
      onCancel={(e) => {
        e.preventDefault();
        if (!pending) close();
      }}
    >
      <div className="planHead">
        <h2>Generate review &amp; slides</h2>
        <button className="icon" disabled={pending} onClick={close} aria-label="Close generation">
          <X />
        </button>
      </div>
      <div className="planBody">
        {!options && !error && <p>Loading generation settings…</p>}
        {options && !options.destination && (
          <p role="alert">Set up the model and connection in Preferences, then reopen Generate.</p>
        )}
        {options && preview && (
          <>
            <details className="choose">
              <summary>
                {ids.length === 1
                  ? papers.find((p) => p.id === ids[0])?.title
                  : ids.length + " papers selected"}{" "}
                <span>Choose more papers</span>
              </summary>
              <input
                type="search"
                aria-label="Filter papers for generation"
                placeholder="Filter by title, author or model"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
              <div className="chooseActions">
                <button onClick={() => setIds([...new Set([...ids, ...rows.map((p) => p.id)])])}>
                  Select visible ({rows.length})
                </button>
                <button onClick={() => setIds([])}>Clear all</button>
              </div>
              <div className="choices">
                {rows.map((p) => (
                  <label key={p.id}>
                    <input
                      type="checkbox"
                      checked={ids.includes(p.id)}
                      onChange={(e) =>
                        setIds(e.target.checked ? [...ids, p.id] : ids.filter((id) => id !== p.id))
                      }
                    />
                    <span>
                      {p.title}
                      <small>
                        {p.author} · {options.papers[p.id]?.previous || (p.draft ? "Draft" : "New")}
                      </small>
                    </span>
                  </label>
                ))}
              </div>
            </details>
            {options.destination && (
              <div className="provider">
                <div className="modelActions">
                  <label htmlFor="runModel">Model for this run</label>
                  <button onClick={fetchModels} disabled={fetching || pending}>
                    {fetching ? <LoaderCircle className="spin" /> : <RefreshCw />}
                    {fetching
                      ? "Fetching…"
                      : options.models.length
                        ? "Refresh models"
                        : "Fetch models"}
                  </button>
                </div>
                <select
                  id="runModel"
                  disabled={fetching || pending}
                  value={runModel || options.model}
                  onChange={(e) =>
                    setRunModel(e.target.value === options.model ? "" : e.target.value)
                  }
                >
                  <option value={options.model}>{options.model} (default)</option>
                  {options.models
                    .filter((m) => m !== options.model)
                    .map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                </select>
                <small>{options.destination}</small>
              </div>
            )}
            {!options.stored && options.destination && (
              <label>
                API key, if required
                <input
                  type="password"
                  autoComplete="off"
                  value={token}
                  disabled={fetching || pending}
                  onChange={(e) => {
                    setToken(e.target.value);
                    setRunModel("");
                    setOptions({ ...options, models: [] });
                  }}
                  placeholder="Only used for this run"
                />
              </label>
            )}
            {available.length > 0 && (
              <label>
                <input
                  type="checkbox"
                  checked={reuse}
                  onChange={(e) => setReuse(e.target.checked)}
                />
                Reuse verified sections for slides ({available.length}). Uncheck to write a new
                review.
              </label>
            )}
            <label>
              Slide focus
              <input
                type="text"
                placeholder="Automatic, or enter keywords such as controls and limitations"
                value={focus ?? (ids.length === 1 ? preview.focus : "")}
                onChange={(e) => setFocus(e.target.value)}
              />
            </label>
            <details className="prompts">
              <summary>Review and slide instructions</summary>
              <p>
                Defaults follow each paper’s settings. Previewing the first selection. Edits apply
                to all selected papers.
              </p>
              {full > 0 && (
                <label>
                  Review prompt
                  <textarea
                    rows={6}
                    value={review ?? preview.review}
                    onChange={(e) => setReview(e.target.value)}
                  />
                </label>
              )}
              <label>
                Slide prompt
                <textarea
                  rows={6}
                  value={slides ?? preview.slides}
                  onChange={(e) => setSlides(e.target.value)}
                />
              </label>
              <button
                className="link"
                onClick={() => {
                  setFocus(undefined);
                  setReview(undefined);
                  setSlides(undefined);
                }}
              >
                Reset to paper settings
              </button>
            </details>
            {changed && (
              <label>
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                />
                Save edited instructions and focus for these papers
              </label>
            )}
            <label>
              <input
                type="checkbox"
                checked={published}
                onChange={(e) => setPublished(e.target.checked)}
              />
              Prefer PubMed Central artwork (sends DOI to NCBI)
            </label>
            <p className="disclosure">
              {full > 0 &&
                "Full reviews send page-numbered PDF text to the model. MinerU may download on first use. "}
              Slides send verified sections and figure captions. Images stay local. API charges may
              apply.{previous > 0 && " Previous files will be archived before replacement."}
            </p>
          </>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="planFoot">
        <span>
          {full} full review{full === 1 ? "" : "s"} · {ids.length} deck{ids.length === 1 ? "" : "s"}
        </span>
        <button onClick={close} disabled={pending}>
          Cancel
        </button>
        <button
          className="pdf"
          disabled={!ids.length || !options?.destination || !preview || pending || fetching}
          onClick={run}
        >
          {pending ? "Starting…" : full === 0 ? "Regenerate slides" : "Generate review & slides"}
        </button>
      </div>
    </dialog>
  );
}
