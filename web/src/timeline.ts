import { type Paper } from "./library";

export interface Edge {
  a: string;
  b: string;
  method: string;
  mentions: number | null;
  confidence: string;
  stamp: [string, string];
  warnings: string[];
}
export interface MapData {
  manual: string[];
  modes: string[];
  dates: Record<string, [string, string]>[];
  counts: Record<string, number>;
  edges: Edge[];
}
export interface Point {
  paper: Paper;
  x: number;
  y: number;
  count: number;
  incoming: number;
}
export const colors = { out: "#ca5411", in: "#176bb0", both: "#8044b6" };
export function relation(edge: Edge, mutual: boolean, active: string) {
  return mutual ? "both" : edge.a === active ? "out" : "in";
}
function day(date: string) {
  return (
    Date.parse(date.length === 4 ? date + "-07-01" : date.length === 7 ? date + "-15" : date) /
    86400000
  );
}
export function layout(
  papers: Paper[],
  data: MapData,
  mode: number,
  width: number,
  height: number,
) {
  const dates = data.dates[mode];
  const rows = papers.map((p) => ({ paper: p, day: day(dates[p.id]?.[0] || "") }));
  const known = rows.map((r) => r.day).filter(Number.isFinite);
  const start = known.length ? Math.min(...known) : 0;
  const span = known.length ? Math.max(...known) - start : 0;
  const undated = rows.length - known.length;
  const right = width - 34;
  const left = 34;
  const unknownWidth = known.length ? Math.min(150, width * 0.28) : right - left;
  const range = Math.max(1, right - left - (undated ? unknownWidth : 0));
  const scale = range / Math.max(1, span);
  const origin = span ? left : left + range / 2;
  const columns = Math.max(1, Math.floor((unknownWidth - 25) / 14));
  const unknownX = right - (columns - 1) * 7;
  const ids = new Set(papers.map((p) => p.id));
  const incoming = new Map<string, number>();
  const pairs = new Map<string, Edge[]>();
  for (const edge of data.edges) {
    if (!ids.has(edge.a) || !ids.has(edge.b)) continue;
    incoming.set(edge.b, 1 + (incoming.get(edge.b) || 0));
    const key = [edge.a, edge.b].sort().join(":");
    if (!pairs.has(key)) pairs.set(key, []);
    pairs.get(key)!.push(edge);
  }
  const groups = new Map<string, typeof rows>();
  for (const r of rows.sort(
    (a, b) => (a.day || Infinity) - (b.day || Infinity) || a.paper.id.localeCompare(b.paper.id),
  )) {
    const name = r.paper.topics[0] || "Other";
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name)!.push(r);
  }
  const points = new Map<string, Point>();
  const lanes = [...groups.keys()].sort().map((name) => {
    const ends: number[] = [];
    let unmatched = 0;
    const group = groups.get(name)!;
    const cols = Math.min(columns, group.filter((r) => !Number.isFinite(r.day)).length);
    const members = group.map(({ paper, day }) => {
      const x = Number.isFinite(day)
        ? origin + (day - start) * scale
        : unknownX + ((unmatched++ % cols) - (cols - 1) / 2) * 14;
      let slot = ends.findIndex((end) => end <= x);
      if (slot < 0) slot = ends.length;
      ends[slot] = x + 13;
      const n = incoming.get(paper.id) || 0;
      const point = { paper, x, y: slot, count: data.counts[paper.id] ?? n, incoming: n };
      points.set(paper.id, point);
      return point;
    });
    return { name, members, slots: ends.length, y: 0 };
  });
  const padding = Math.min(32, Math.max(5, ((height - 34) / Math.max(1, lanes.length)) * 0.48));
  const step = Math.max(
    0.1,
    (height - 34 - lanes.length * padding) /
      Math.max(
        1,
        lanes.reduce((n, l) => n + l.slots, 0),
      ),
  );
  let y = 34;
  for (const lane of lanes) {
    lane.y = y;
    for (const p of lane.members) p.y = y + padding * 0.75 + (p.y + 0.5) * step;
    y += padding + lane.slots * step;
  }
  return {
    points,
    lanes,
    pairs: [...pairs.values()],
    start,
    span,
    scale,
    origin,
    undated,
    unknownX,
    height: y,
    // The Qt timeline spaces rows 56 units apart before fitting the viewport.
    fitScale: Math.min(1, step / 56),
    padding,
  };
}

export function ticks(
  graph: ReturnType<typeof layout>,
  zoom: number,
  offset: number,
  width: number,
) {
  const { start, span, origin, scale, undated, unknownX } = graph;
  const result: { x: number; label: string }[] = [];
  const at = (x: number) => x * zoom + offset;
  if (undated && at(unknownX) >= 0 && at(unknownX) <= width)
    result.push({ x: at(unknownX), label: "Undated" });
  if (graph.points.size === undated) return result;
  const days = 92 / (scale * zoom);
  const step =
    [1, 7, 15, 31, 92, 183, 365, 730, 1825, 3650, 7300, 18250, 36500].find((n) => n >= days) ||
    365000;
  const first = new Date(start * 86400000);
  if (!span && at(origin) >= 0 && at(origin) <= width) {
    result.push({
      x: at(origin),
      label: first.toLocaleDateString("en-US", {
        year: "numeric",
        month: "short",
        timeZone: "UTC",
      }),
    });
    return result;
  }
  const d = new Date(first);
  if (step >= 365) d.setUTCMonth(0, 1);
  else if (step >= 31) d.setUTCDate(1);
  while (d.valueOf() / 86400000 <= start + span) {
    const x = at(origin + (d.valueOf() / 86400000 - start) * scale);
    if (x >= 0 && x <= width && result.every((t) => Math.abs(t.x - x) > 76)) {
      const label = d.toLocaleDateString("en-US", {
        year: "numeric",
        month: step < 365 ? "short" : undefined,
        day: step < 31 ? "numeric" : undefined,
        timeZone: "UTC",
      });
      result.push({ x, label });
    }
    if (step >= 365) d.setUTCFullYear(d.getUTCFullYear() + step / 365);
    else if (step >= 31) d.setUTCMonth(d.getUTCMonth() + Math.round(step / 31));
    else d.setUTCDate(d.getUTCDate() + step);
  }
  if (!result.some((t) => t.label !== "Undated") && at(origin) >= 0 && at(origin) <= width)
    result.push({ x: at(origin), label: String(first.getUTCFullYear()) });
  return result;
}

// Keep in sync with atlas.map.dot_radius, including the selected-dot boost.
export function radius(point: Point, zoom: number, selected: boolean) {
  const base = 3 + 1.7 * Math.log1p(point.count);
  const scale = zoom <= 1 ? zoom : 1 + 0.22 * Math.log(zoom);
  return Math.max(0.9, base * scale) + (selected ? Math.max(1.5, 4 * Math.min(1, zoom)) : 0);
}

type Box = { x: number; y: number; width: number; height: number };
const measure = document.createElement("canvas").getContext("2d")!;
export const labelFont = '12px "Inter Variable", sans-serif';

export function placeLabels(
  graph: ReturnType<typeof layout>,
  view: { x: number; y: number; z: number },
  width: number,
  height: number,
  selected: string,
  neighbors: Set<string>,
) {
  const { x, y, z } = view;
  const labels = new Map<string, { x: number; y: number; text: string }>();
  const occupied: Box[] = [];
  if (graph.padding * z >= 21) {
    for (const lane of graph.lanes) occupied.push({ x: 0, y: y + lane.y * z, width, height: 20 });
  }
  const candidates = [];
  for (const point of graph.points.values()) {
    const cx = x + point.x * z,
      cy = y + point.y * z,
      id = point.paper.id;
    const r = radius(point, z * graph.fitScale, selected === id);
    if (cx + r < 0 || cx - r > width || cy + r < 32 || cy - r > height) continue;
    occupied.push({ x: cx - r, y: cy - r, width: r * 2, height: r * 2 });
    if (cx < 0 || cx > width || cy < 32 || cy > height) continue;
    if (z >= 3 || graph.points.size < 15 || id === selected)
      candidates.push({
        point,
        cx,
        cy,
        r,
        priority: id === selected ? 2 : neighbors.has(id) ? 1 : 0,
      });
  }
  // Place important labels first. Try alternate sides before abbreviating.
  measure.font = labelFont;
  for (const { point, cx, cy, r } of candidates.sort(
    (a, b) => b.priority - a.priority || b.point.count - a.point.count,
  )) {
    const { id, title, author } = point.paper;
    const choices =
      z >= 8
        ? [
            title.slice(0, 45) + (title.length > 45 ? "…" : ""),
            title.slice(0, 24) + (title.length > 24 ? "…" : ""),
            author,
          ]
        : [author];
    for (const text of choices) {
      if (!text) continue;
      const w = Math.ceil(measure.measureText(text).width) + 10;
      const spot = [
        [cx + r + 3, cy - 10],
        [cx - r - 3 - w, cy - 10],
        [cx - w / 2, cy - r - 23],
        [cx - w / 2, cy + r + 3],
      ].find(
        ([l, t]) =>
          l >= 1 &&
          l + w <= width &&
          t >= 33 &&
          t + 20 <= height &&
          !occupied.some(
            (b) => l < b.x + b.width && l + w > b.x && t < b.y + b.height && t + 20 > b.y,
          ),
      );
      if (!spot) continue;
      const [left, top] = spot;
      occupied.push({ x: left, y: top, width: w, height: 20 });
      labels.set(id, { x: left - cx + 5, y: top - cy + 14, text });
      break;
    }
  }
  return labels;
}
