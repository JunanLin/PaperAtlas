import { useState, useRef, useMemo, useEffect, useLayoutEffect } from "react";
import { CloudDownload, Minus, Plus, PanelLeft, Scan, X, Network } from "lucide-react";
import { get, dateLabel, type Paper } from "./library";
import {
  layout,
  radius,
  placeLabels,
  labelFont,
  ticks,
  colors,
  relation,
  type Edge,
  type MapData,
} from "./timeline";

type Props = {
  papers: Paper[];
  source: Paper[];
  selected: string;
  select: (id: string) => void;
  open: (id: string) => void;
  mode: number;
  setMode: (n: number) => void;
  exclude: boolean;
  setExclude: (v: boolean) => void;
  focus: boolean;
  toggleList: () => void;
};
const reset = { z: 1, x: 0, y: 0 };
export default function CitationMap(props: Props) {
  const { papers, source, mode, setMode, exclude, setExclude, focus, toggleList } = props;
  const [data, setData] = useState<MapData>();
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setError(false);
    get<MapData>("/api/map", controller.signal)
      .then(setData)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [source]);
  return (
    <section className="reader map" aria-label="Citation map">
      <div className="mapbar">
        <button
          className="icon"
          aria-label={focus ? "Show list" : "Toggle paper list"}
          onClick={toggleList}
        >
          <PanelLeft />
        </button>
        <select
          aria-label="Timeline"
          value={mode}
          onChange={(e) => setMode(Number(e.target.value))}
        >
          {data?.modes.map((m, i) => (
            <option key={m} value={i}>
              {m}
            </option>
          ))}
        </select>
        <label>
          <input type="checkbox" checked={exclude} onChange={(e) => setExclude(e.target.checked)} />{" "}
          Exclude reviews
        </label>
        {data && (
          <Lookup data={data} mode={mode} papers={papers} source={source} refresh={setData} />
        )}
      </div>
      {error ? (
        <p className="empty">Map unavailable. Refresh the library to retry.</p>
      ) : !data ? (
        <p className="empty">Loading citations…</p>
      ) : !papers.length ? (
        <p className="empty">No papers match these filters.</p>
      ) : (
        <Graph {...props} data={data} />
      )}
    </section>
  );
}

function Graph({ papers, selected, select, open, mode, data, focus }: Props & { data: MapData }) {
  const area = useRef<HTMLDivElement>(null);
  const [size, resize] = useState({ w: 800, h: 540 });
  const { w, h } = size;
  // The divider changes the visible crop, not the coordinates used to lay out papers.
  const panelOpen = Boolean(selected);
  const [frame, setFrame] = useState(size);
  useLayoutEffect(() => {
    const el = area.current!;
    const measure = () => {
      const next = { w: el.clientWidth, h: el.clientHeight };
      resize(next);
      setFrame(next);
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [panelOpen, focus, papers, mode, data]);
  const bounds = panelOpen ? frame : size;
  const graph = useMemo(
    () => layout(papers, data, mode, bounds.w, bounds.h),
    [papers, data, mode, bounds],
  );
  const [view, setView] = useState(reset);
  const [pair, setPair] = useState<Edge[]>();
  const [hover, setHover] = useState("");
  const drag = useRef<{ x: number; y: number; moved: boolean; view: typeof reset } | null>(null);
  const target = useRef<{ id: string; left: number; top: number; z: number } | null>(null);
  const animation = useRef(0);
  function cancelPan() {
    target.current = null;
    cancelAnimationFrame(animation.current);
  }
  const current = graph.points.get(selected);
  const highlight = graph.points.get(hover);
  const { x, y, z } = view;
  const px = (n: number) => n * z + x,
    py = (n: number) => n * z + y;
  const marks = ticks(graph, z, x, w);
  const connections = new Map<string, keyof typeof colors>();
  for (const edges of graph.pairs) {
    const e = edges[0];
    if (selected === e.a || selected === e.b)
      connections.set(selected === e.a ? e.b : e.a, relation(e, edges.length > 1, selected));
  }
  const labels = placeLabels(
    graph,
    view,
    Math.max(w, bounds.w),
    Math.max(h, bounds.h),
    selected,
    new Set(connections.keys()),
  );
  function zoom(factor: number, cx = w / 2, cy = h / 2) {
    cancelPan();
    setView((v) => {
      const scale = Math.min(35, Math.max(0.35, v.z * factor));
      return { z: scale, x: cx - ((cx - v.x) * scale) / v.z, y: cy - ((cy - v.y) * scale) / v.z };
    });
  }
  useEffect(() => {
    const el = area.current!;
    const observer = new ResizeObserver(() => resize({ w: el.clientWidth, h: el.clientHeight }));
    observer.observe(el);
    function wheel(e: WheelEvent) {
      e.preventDefault();
      const rect = el.getBoundingClientRect();
      zoom(
        Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : e.deltaMode ? 0.06 : 0.002)),
        e.clientX - rect.left,
        e.clientY - rect.top,
      );
    }
    el.addEventListener("wheel", wheel, { passive: false });
    return () => {
      observer.disconnect();
      el.removeEventListener("wheel", wheel);
    };
  }, []);
  useEffect(() => {
    setView(reset);
    setPair(undefined);
    setHover("");
  }, [papers, mode, data]);
  useLayoutEffect(() => {
    const clicked = target.current;
    if (!current || !clicked || clicked.id !== selected) {
      target.current = null;
      return;
    }
    // Opening the reader can change both the plot origin and the timeline layout.
    // Start at the clicked screen position and finish in the new visible rectangle.
    const rect = area.current!.getBoundingClientRect();
    const { z } = clicked;
    const destX = current.x * z,
      destY = current.y * z;
    const fromX = clicked.left - rect.left,
      fromY = clicked.top - rect.top;
    const duration = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 340;
    const start = performance.now();
    function pan(now: number) {
      const t = duration ? Math.min(1, Math.max(0, (now - start) / duration)) : 1;
      const ease = t * t * (3 - 2 * t);
      setView({
        x: fromX + (rect.width / 2 - fromX) * ease - destX,
        y: fromY + (rect.height / 2 - fromY) * ease - destY,
        z,
      });
      if (t < 1) animation.current = requestAnimationFrame(pan);
      else
        animation.current = requestAnimationFrame(() => {
          target.current = null;
        });
    }
    pan(start);
    return () => cancelAnimationFrame(animation.current);
  }, [current, selected]);
  useEffect(() => {
    if (!current || target.current?.id === selected) return;
    // Center only on selection or layout changes, never on a crop alone.
    setView((v) => {
      const cx = current.x * v.z + v.x,
        cy = current.y * v.z + v.y;
      if (cx > 15 && cx < w - 15 && cy > 40 && cy < h - 12) return v;
      return { ...v, x: w / 2 - current.x * v.z, y: h / 2 - current.y * v.z };
    });
  }, [current]);
  useEffect(() => setPair(undefined), [selected]);
  function chooseDot(id: string) {
    cancelPan();
    const dot = graph.points.get(id);
    if (dot) {
      const rect = area.current!.getBoundingClientRect();
      target.current = { id, left: rect.left + px(dot.x), top: rect.top + py(dot.y), z };
    }
    choose(id);
  }
  function choose(id: string) {
    setPair(undefined);
    setHover("");
    select(id);
  }
  const visiblePair =
    pair && graph.points.has(pair[0].a) && graph.points.has(pair[0].b) ? pair : undefined;
  const dates = data.dates[mode];
  const graphHeight = graph.height;
  return (
    <>
      <div className="legend">
        <b style={{ color: colors.out }}>Cites →</b>
        <b style={{ color: colors.in }}>← Cited by</b>
        <b style={{ color: colors.both }}>↔ Both</b>
        <span>Thicker lines = more mentions</span>
        <span>Dashed = check evidence</span>{" "}
        <div className="zoomMap">
          <button aria-label="Zoom out" onClick={() => zoom(0.8)}>
            <Minus />
          </button>
          <button aria-label="Zoom in" onClick={() => zoom(1.25)}>
            <Plus />
          </button>
          <button
            onClick={() => {
              cancelPan();
              setFrame(size);
              setView(reset);
            }}
          >
            <Scan />
            Fit
          </button>
        </div>
      </div>
      <div className="plot" ref={area}>
        <svg
          width="100%"
          height="100%"
          aria-label="Citation timeline"
          onPointerDown={(e) => {
            if (e.button !== 0) return;
            cancelPan();
            drag.current = { x: e.clientX, y: e.clientY, moved: false, view };
          }}
          onPointerMove={(e) => {
            const d = drag.current;
            if (!d) return;
            const dx = e.clientX - d.x,
              dy = e.clientY - d.y;
            if (!d.moved && Math.hypot(dx, dy) < 4) return;
            d.moved = true;
            e.currentTarget.setPointerCapture(e.pointerId);
            setHover("");
            setView({ ...d.view, x: d.view.x + dx, y: d.view.y + dy });
          }}
          onPointerCancel={() => (drag.current = null)}
          onPointerUp={(e) => {
            if (!drag.current?.moved && e.target === e.currentTarget) choose("");
            drag.current = null;
          }}
        >
          <g pointerEvents="none">
            {graph.lanes.map((l, i) => (
              <rect
                key={l.name}
                x={0}
                y={py(l.y)}
                width={w}
                height={((graph.lanes[i + 1]?.y ?? graphHeight) - l.y) * z}
                fill={i % 2 ? "#f6f9fa" : "white"}
              />
            ))}
            {marks.map((m) => (
              <line
                key={m.x}
                x1={m.x}
                x2={m.x}
                y1={30}
                y2={h}
                stroke="#dce6e9"
                strokeDasharray="3 4"
              />
            ))}
          </g>
          {[...graph.pairs]
            .sort(
              (a, b) =>
                Number([a[0].a, a[0].b].includes(selected)) -
                Number([b[0].a, b[0].b].includes(selected)),
            )
            .map((edges) => {
              const [e, reverse] = edges,
                a = graph.points.get(e.a)!,
                b = graph.points.get(e.b)!;
              const ax = px(a.x),
                ay = py(a.y),
                bx = px(b.x),
                by = py(b.y);
              const hot = e.a === selected || e.b === selected || edges[0] === pair?.[0];
              const color = hot
                ? colors[relation(e, !!reverse, selected === e.b ? e.b : e.a)]
                : "#806b65";
              const thick = Math.min(
                3.5,
                Math.log(Math.max(1, e.mentions || 1, reverse?.mentions || 1)),
              );
              const length = Math.hypot(bx - ax, by - ay);
              return (
                <g
                  key={e.a + ":" + e.b}
                  className="edge"
                  onClick={() => {
                    setPair(edges);
                    setHover("");
                  }}
                >
                  <line x1={ax} x2={bx} y1={ay} y2={by} stroke="transparent" strokeWidth={8} />
                  <g
                    pointerEvents="none"
                    fill={color}
                    opacity={hot ? 0.7 : selected ? 0.045 : 0.17}
                  >
                    <line
                      x1={ax}
                      x2={bx}
                      y1={ay}
                      y2={by}
                      stroke={color}
                      strokeWidth={(hot ? 2 : 0.85) + thick * 0.7}
                      strokeDasharray={edges.some((d) => d.warnings[mode]) ? "5 4" : undefined}
                    />
                    {length > 32 && (hot || z > 1.7) && (
                      <g
                        transform={
                          "translate(" +
                          (ax + bx) / 2 +
                          " " +
                          (ay + by) / 2 +
                          ") rotate(" +
                          (Math.atan2(by - ay, bx - ax) * 180) / Math.PI +
                          ")"
                        }
                      >
                        <path d="M0 -4 L8 0 L0 4Z" />
                        {reverse && <path d="M0 -4 L-8 0 L0 4Z" />}
                      </g>
                    )}
                  </g>
                </g>
              );
            })}
          <g pointerEvents="none">
            {graph.padding * z >= 21 &&
              graph.lanes.map((l) => (
                <g key={l.name} transform={"translate(0 " + py(l.y) + ")"}>
                  <rect width={w} height={20} fill="#ffecdc" opacity=".91" />
                  <text x={12} y={14} fill="#99400a" fontWeight="600">
                    {l.name} · {l.members.length}
                  </text>
                </g>
              ))}
          </g>
          {[...graph.points.values()]
            .sort((a, b) => Number(a === current) - Number(b === current))
            .map((p) => {
              const id = p.paper.id,
                rel = connections.get(id),
                active = p === current;
              const r = radius(p, z * graph.fitScale, active);
              const label = labels.get(id);
              const color = active ? "#fc6417" : rel ? colors[rel] : "#96565a";
              return (
                <g
                  className="dot"
                  key={id}
                  role="button"
                  tabIndex={0}
                  aria-label={p.paper.title}
                  aria-pressed={active}
                  transform={"translate(" + px(p.x) + " " + py(p.y) + ")"}
                  onPointerEnter={(e) => {
                    if (!drag.current && e.pointerType === "mouse") setHover(id);
                  }}
                  onPointerLeave={() => setHover("")}
                  onClick={() => chooseDot(active ? "" : id)}
                  onDoubleClick={() => open(id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") chooseDot(active ? "" : id);
                  }}
                >
                  {r < 5 && <rect x={-5} y={-5} width={10} height={10} fill="transparent" />}
                  <circle
                    r={r}
                    opacity={active ? 1 : rel ? 0.48 : selected ? 0.1 : 0.25}
                    fill={color}
                    stroke="white"
                    strokeWidth={Math.min(1.2, r * 0.35)}
                  />
                  {label && (
                    <text
                      pointerEvents="bounding-box"
                      x={label.x}
                      y={label.y}
                      style={{ font: labelFont }}
                      fill="#343437"
                      stroke="white"
                      strokeWidth="3"
                      paintOrder="stroke"
                    >
                      {label.text}
                    </text>
                  )}
                </g>
              );
            })}
          <g pointerEvents="none">
            <rect width={w} height={32} fill="#f4f7f8" />
            {marks.map((m) => (
              <text
                key={m.x}
                x={Math.max(34, Math.min(w - 34, m.x))}
                y={21}
                textAnchor="middle"
                fill="#4c6370"
              >
                {m.label}
              </text>
            ))}
          </g>
        </svg>
        {highlight && (
          <div
            className="mapTip"
            style={{
              left: Math.max(5, Math.min(w - 271, px(highlight.x) + 14)),
              top: Math.max(4, Math.min(h - 145, py(highlight.y) + 10)),
            }}
          >
            <strong>{highlight.paper.title}</strong>
            {dateLabel(dates[hover]?.[0])} · {dates[hover]?.[1]}
            <br />
            {highlight.count}{" "}
            {data.counts[hover] != null ? "OpenAlex citations" : "incoming matches in view"}
            {highlight.paper.reviewSignal && (
              <div>Likely review · {highlight.paper.reviewSignal}</div>
            )}
          </div>
        )}
      </div>
      <div className="mapInfo">
        {visiblePair ? (
          <>
            <button
              className="icon dismiss"
              aria-label="Close evidence"
              onClick={() => setPair(undefined)}
            >
              <X />
            </button>
            {visiblePair.map((e) => (
              <Evidence
                key={e.a + ":" + e.b}
                edge={e}
                mode={mode}
                dates={dates}
                a={graph.points.get(e.a)!.paper}
                b={graph.points.get(e.b)!.paper}
                choose={choose}
              />
            ))}
          </>
        ) : current ? (
          <>
            <p>
              {current.paper.author} · {dateLabel(dates[selected]?.[0])} · {dates[selected]?.[1]} ·{" "}
              {connections.size} matches{" "}
              {data.counts[selected] != null && " · " + current.count + " OpenAlex citations"}
            </p>
            {connections.size > 0 && (
              <div className="related">
                {[...connections].map(([id, kind]) => (
                  <button key={id} style={{ color: colors[kind] }} onClick={() => choose(id)}>
                    {kind === "both" ? "↔" : kind === "out" ? "→" : "←"}{" "}
                    {graph.points.get(id)!.paper.author} {dates[id]?.[0]?.slice(0, 4)}
                  </button>
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="summary">
            <Network />
            {papers.length} papers · {graph.pairs.length} connections · {graph.undated} undated{" "}
            <span>Select a dot to trace citations or a line for evidence.</span>
          </div>
        )}
      </div>
    </>
  );
}

function Evidence({
  edge,
  mode,
  dates,
  a,
  b,
  choose,
}: {
  edge: Edge;
  mode: number;
  dates: MapData["dates"][number];
  a: Paper;
  b: Paper;
  choose: (id: string) => void;
}) {
  const [text, setText] = useState("");
  useEffect(() => {
    const c = new AbortController();
    get<{ evidence: string }>("/api/map/" + edge.a + "/" + edge.b, c.signal)
      .then((r) => setText(r.evidence))
      .catch(() => {
        if (!c.signal.aborted) setText("Evidence unavailable");
      });
    return () => c.abort();
  }, [edge]);
  return (
    <div className="evidence">
      <button className="link" onClick={() => choose(a.id)}>
        {a.title}
      </button>{" "}
      →{" "}
      <button className="link" onClick={() => choose(b.id)}>
        {b.title}
      </button>
      <p>
        {[edge.method, text, (edge.mentions ?? "Unknown") + " in-text mentions", edge.confidence]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <p>
        {dateLabel(dates[a.id][0])} → {dateLabel(dates[b.id][0])} · Citing PDF · {edge.stamp[1]}{" "}
        {edge.stamp[0]}
      </p>
      <strong>{edge.warnings[mode]}</strong>
    </div>
  );
}

function Lookup({
  data,
  mode,
  papers,
  source,
  refresh,
}: {
  data: MapData;
  mode: number;
  papers: Paper[];
  source: Paper[];
  refresh: (d: MapData) => void;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const [titles, setTitles] = useState(false);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const stop = useRef(false);
  useEffect(
    () => () => {
      stop.current = true;
    },
    [],
  );
  const missing = papers.filter(
    (p) => (data.dates[mode][p.id]?.[0] || "").length < 10 && (mode || !data.manual.includes(p.id)),
  );
  async function run(counts: boolean) {
    const ids = (counts ? source : missing).map((p) => p.id);
    const step = counts ? 30 : 1;
    const action = counts ? "counts" : mode ? "journal" : "first";
    stop.current = false;
    setBusy(true);
    let found = 0;
    try {
      for (let i = 0; i < ids.length && !stop.current; i += step) {
        setStatus("Looking up " + (i + 1) + " of " + ids.length + "…");
        const response = await fetch("/api/map/lookup/" + action + "?titles=" + titles, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-PaperAtlas-Lookup": "confirmed" },
          body: JSON.stringify(ids.slice(i, i + step)),
        });
        if (!response.ok) throw new Error();
        found += (await response.json()).found;
      }
      setStatus(
        (stop.current ? "Stopped. " : "") +
          found +
          (counts ? " counts matched." : " exact dates found."),
      );
    } catch {
      setStatus("Lookup interrupted. Check the connection and try again.");
    }
    try {
      refresh(await get<MapData>("/api/map"));
    } catch {
      setStatus("Refresh the library to see the latest results.");
    }
    setBusy(false);
  }
  return (
    <>
      <button className="lookupButton" onClick={() => modal.current?.showModal()}>
        <CloudDownload />
        {busy ? "Updating…" : "Lookups"}
      </button>
      <dialog className="lookups" ref={modal}>
        <button
          className="icon dismiss"
          aria-label="Close lookups"
          onClick={() => modal.current?.close()}
        >
          <X />
        </button>
        <h2>Online lookups</h2>
        <p>Results stay in the local server until it stops. No PDFs are sent.</p>
        <h3>{data.modes[mode]}</h3>
        <p>
          Check identifiers for incomplete dates in this view with{" "}
          {mode ? "Crossref" : "Crossref, OpenAlex, PubMed, arXiv and bioRxiv"}.
        </p>
        <label>
          <input
            type="checkbox"
            checked={titles}
            disabled={busy}
            onChange={(e) => setTitles(e.target.checked)}
          />
          Search OpenAlex by title for missing identifiers
        </label>
        <button disabled={busy || !missing.length} onClick={() => run(false)}>
          Find missing dates ({missing.length})
        </button>
        <h3>Citation counts</h3>
        <p>
          Send DOIs to OpenAlex for the entire library, then search by title for unmatched papers.
        </p>
        <button disabled={busy} onClick={() => run(true)}>
          Update citation counts ({source.length})
        </button>
        <p role="status">{status}</p>
        {busy && (
          <button
            onClick={() => {
              stop.current = true;
              setStatus("Stopping after this batch…");
            }}
          >
            Stop after current batch
          </button>
        )}
      </dialog>
    </>
  );
}
