import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  BookOpen,
  CalendarDays,
  ChevronRight,
  Download,
  FileText,
  Maximize,
  Minimize,
  Network,
  NotebookText,
  Presentation,
  Sparkles,
  UserRound,
} from "lucide-react";
import Markdown from "react-markdown";
import { dateLabel, get, paperPath, type Paper } from "./library";
import Slides from "./Slides";

type Tab = "Overview" | "Review" | "Slides" | "Citations";
type Props = {
  paper: Paper;
  papers: Paper[];
  jump: (id: string) => void;
  focus: boolean;
  toggleFocus: () => void;
  back: () => void;
  generate: () => void;
  running: boolean;
  panel?: boolean;
};

function Review({ paper, jump }: { paper: Paper; jump: Props["jump"] }) {
  const [review, setReview] = useState<string>();
  const [error, setError] = useState(false);
  useEffect(() => {
    setError(false);
    const controller = new AbortController();
    get<{ text: string }>(paperPath(paper.id, "review"), controller.signal)
      .then((data) => setReview(data.text))
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [paper]);
  if (error) return <p>Couldn’t read the review. Refresh the library and try again.</p>;
  if (review === undefined) return <p>Loading review…</p>;
  if (!review.trim()) return <p>This review is empty.</p>;
  return (
    <div className="prose">
      {paper.draft && (
        <p role="alert">
          This is a draft. Check quotations before using it. No new slides were saved.
        </p>
      )}
      <Markdown
        skipHtml
        components={{
          img: () => null,
          a: ({ href, children }) => {
            const id = href?.match(/^\.\.\/([a-zA-Z0-9_-]+)\/review\.md$/)?.[1];
            if (id)
              return (
                <button className="link" onClick={() => jump(id)}>
                  {children}
                </button>
              );
            return href && /^https?:\/\//i.test(href) ? (
              <a href={href} target="_blank" rel="noreferrer">
                {children}
              </a>
            ) : (
              <>{children}</>
            );
          },
        }}
      >
        {review}
      </Markdown>
    </div>
  );
}

export default function Reader({
  paper: p,
  papers,
  jump,
  focus,
  toggleFocus,
  back,
  generate,
  running,
  panel = false,
}: Props) {
  const [expanded, setExpanded] = useState(true);
  const [section, setTab] = useState<Tab | "PDF">("Overview");
  const tab =
    (section === "Review" && !p.review && !panel) ||
    (section === "Slides" && !p.slides && !panel) ||
    (section === "PDF" && !p.pdf)
      ? "Overview"
      : section;
  const matches = papers.filter(
    (q) => q.id !== p.id && (q.links.includes(p.id) || p.links.includes(q.id)),
  );
  const tabs = [
    { name: "Overview", icon: BookOpen, show: true },
    { name: "Review", icon: NotebookText, show: panel || p.review },
    { name: "Slides", icon: Presentation, show: panel || p.slides },
    { name: "Citations", icon: Network, show: true },
  ] as const;
  const heading = (
    <>
      <div className="topics">
        {p.topics.map((t) => (
          <span key={t}>{t}</span>
        ))}
      </div>
      <h1>{p.title}</h1>
      <div className="meta">
        <span>
          <UserRound />
          {p.author}
        </span>
        <span>
          <CalendarDays />
          {dateLabel(p.first)}
        </span>
        {p.page_count && (
          <span>
            <FileText />
            {p.page_count} pages
          </span>
        )}
      </div>
      {p.original && (
        <a className="original" href={p.original} target="_blank" rel="noreferrer">
          {p.doi ? "doi.org/" + p.doi : "Original paper"}
          <ArrowUpRight />
        </a>
      )}
    </>
  );
  return (
    <section className="reader" aria-label="Paper reader">
      <div className="toolbar">
        <button className="back icon" onClick={back} aria-label="Back to papers">
          <ArrowLeft />
        </button>
        <nav aria-label="Paper sections">
          {tabs.map(
            ({ name, icon: Icon, show }) =>
              show && (
                <button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}>
                  <Icon />
                  {name === "Review" && panel
                    ? "Summary"
                    : name === "Review" && p.draft
                      ? "Draft"
                      : name}
                  {name === "Citations" && <span className="count">{matches.length}</span>}
                </button>
              ),
          )}
        </nav>
        <button
          className="icon expand"
          aria-label={focus ? "Show library" : "Focus on paper"}
          onClick={toggleFocus}
        >
          {focus ? <Minimize /> : <Maximize />}
        </button>
        <button
          className="generate"
          data-tip="Generate a paper review and presentation slides"
          aria-label="Generate review and slides"
          disabled={running}
          onClick={generate}
        >
          <Sparkles />
          <span>Generate</span>
        </button>
        {p.pdf &&
          (tab === "PDF" || !navigator.pdfViewerEnabled ? (
            <a className="pdf" href={paperPath(p.id, "pdf")} target="_blank" rel="noreferrer">
              <FileText />
              <span>Open </span>PDF
              <ArrowUpRight />
            </a>
          ) : (
            <button className="pdf" onClick={() => setTab("PDF")}>
              <FileText />
              <span>Read </span>PDF
            </button>
          ))}
      </div>
      {tab === "PDF" ? (
        <iframe
          className="document"
          src={paperPath(p.id, "pdf") + "#view=FitH"}
          title={"PDF · " + p.title}
        />
      ) : (
        <div className="scroll" key={tab} tabIndex={0}>
          <article>
            {tab === "Overview" && (
              <>
                {heading}
                <section className="abstract">
                  <h2>
                    <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                      <ChevronRight />
                      Abstract
                    </button>
                  </h2>
                  {expanded && <p>{p.abstract || "No abstract available."}</p>}
                </section>
              </>
            )}
            {panel && (tab === "Overview" || tab === "Review") && (
              <section className="panelSummary">
                <h2>Summary{p.draft ? " (draft)" : ""}</h2>
                {p.review ? (
                  tab === "Overview" ? (
                    <button className="link" onClick={() => setTab("Review")}>
                      Read summary
                    </button>
                  ) : (
                    <Review paper={p} jump={jump} />
                  )
                ) : (
                  <p>Use Generate to run a review and create the summary.</p>
                )}
              </section>
            )}
            {!panel && tab === "Review" && <Review paper={p} jump={jump} />}
            {panel && !p.slides && (tab === "Overview" || tab === "Slides") && (
              <section className="missingSlides">
                <h2>Slides</h2>
                <p>Use Generate to run a review and create the slides.</p>
              </section>
            )}
            {(tab === "Overview" || tab === "Slides") && p.slides && (
              <section className="slides">
                <div className="line">
                  <h2>Slides</h2>
                  <a className="download" href={paperPath(p.id, "slides.pptx")}>
                    <Download />
                    PowerPoint
                  </a>
                </div>
                <p>Click a figure or table to enlarge it</p>
                {p.draft && <p>These slides are from the previous review.</p>}
                <Slides paper={p} />
              </section>
            )}
            {tab === "Citations" && (
              <>
                {heading}
                <section className="citations">
                  <h2>Library citation matches</h2>
                  {!matches.length && <p>No matching citations in this library.</p>}
                  {matches.map((q) => (
                    <button key={q.id} onClick={() => jump(q.id)}>
                      <span>
                        <small>
                          {p.links.includes(q.id)
                            ? q.links.includes(p.id)
                              ? "Both"
                              : "Cites"
                            : "Cited by"}{" "}
                          · {q.author} · {dateLabel(q.first)}
                        </small>
                        {q.title}
                      </span>
                      <ChevronRight />
                    </button>
                  ))}
                </section>
              </>
            )}
            {tab === "Overview" && (
              <details>
                <summary>Paper details</summary>
                <dl>
                  {[
                    ["First appearance", dateLabel(p.first)],
                    ["Date source", p.date_source],
                    ["Collections", p.collections.join(", ")],
                    ["DOI", p.doi],
                  ].map(
                    ([label, value]) =>
                      value && (
                        <div key={label}>
                          <dt>{label}</dt>
                          <dd>{value}</dd>
                        </div>
                      ),
                  )}
                </dl>
              </details>
            )}
          </article>
        </div>
      )}
    </section>
  );
}
