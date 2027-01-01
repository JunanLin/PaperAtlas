export interface Paper {
  id: string;
  title: string;
  author: string;
  first: string;
  date_source: string;
  page_count: number | "";
  doi: string;
  abstract: string;
  topics: string[];
  collections: string[];
  keywords: string;
  original: string;
  links: string[];
  pdf: boolean;
  reviewSignal: string;
  review: boolean;
  draft: boolean;
  slides: boolean;
}

export interface Library {
  papers: Paper[];
  profile: string;
  selected: string | null;
}

export function paperPath(id: string, file: string) {
  return "/api/papers/" + encodeURIComponent(id) + "/" + file;
}

export async function get<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error("Could not load " + url);
  return response.json();
}

export function dateLabel(date: string) {
  if (!/^\d{4}-\d{2}(-\d{2})?$/.test(date)) return date || "Undated";
  const d = new Date(date);
  if (isNaN(d.getTime())) return date;
  return d.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: date.length === 10 ? "numeric" : undefined,
    timeZone: "UTC",
  });
}
