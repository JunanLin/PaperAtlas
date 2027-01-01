import { useEffect, useRef, useState } from "react";
import { Minus, Plus, X } from "lucide-react";
import { get, paperPath, type Paper } from "./library";

interface Shape {
  x: number;
  y: number;
  w: number;
  h: number;
  image?: string;
  line?: boolean;
  text?: string;
  color?: string;
  size: number;
  bold: boolean;
  font: string;
  top: boolean;
}

export default function Slides({ paper }: { paper: Paper }) {
  const [slides, setSlides] = useState<Shape[][]>();
  const [image, setImage] = useState("");
  const [error, setError] = useState(false);
  useEffect(() => {
    setError(false);
    const controller = new AbortController();
    get<Shape[][]>(paperPath(paper.id, "slides"), controller.signal)
      .then(setSlides)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [paper]);
  if (error || slides?.length === 0)
    return <p>Preview unavailable. Download the PowerPoint to view it.</p>;
  if (!slides) return <p>Loading slides…</p>;
  return (
    <>
      {slides.map((slide, i) => (
        <div key={i} className="slide" role="group" aria-label={"Slide " + (i + 1)}>
          {slide.map((s, j) => {
            const position = {
              left: s.x * 100 + "%",
              top: s.y * 100 + "%",
              width: s.w * 100 + "%",
              height: s.h * 100 + "%",
            };
            if (s.image)
              return (
                <button key={j} style={position} onClick={() => setImage(s.image!)}>
                  <img alt={"Enlarge figure on slide " + (i + 1)} src={s.image} />
                </button>
              );
            if (s.line) return <div key={j} style={position} className="rule" />;
            return (
              <div
                key={j}
                style={{
                  ...position,
                  fontSize: s.size * 100 + "cqw",
                  fontWeight: s.bold ? 700 : 400,
                  fontFamily: s.font,
                  color: s.color,
                  alignItems: s.top ? "start" : "center",
                }}
              >
                {s.text}
              </div>
            );
          })}
        </div>
      ))}
      {image && <Figure image={image} close={() => setImage("")} />}
    </>
  );
}

function Figure({ image, close }: { image: string; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const picture = useRef<HTMLImageElement>(null);
  const [scale, setScale] = useState(1);
  const zoom = useRef({ scale: 1, x: 0, y: 0, fit: true });
  const drag = useRef<{ x: number; y: number } | undefined>(undefined);
  function move(scale: number, x: number, y: number, fit = false) {
    const img = picture.current!,
      area = stage.current!;
    const maxX = Math.max(0, (img.naturalWidth * scale - area.clientWidth) / 2);
    const maxY = Math.max(0, (img.naturalHeight * scale - area.clientHeight) / 2);
    x = Math.max(-maxX, Math.min(maxX, x));
    y = Math.max(-maxY, Math.min(maxY, y));
    zoom.current = { scale, x, y, fit };
    img.style.transform = "translate(" + x + "px," + y + "px) scale(" + scale + ")";
    setScale(scale);
  }
  function fit() {
    const img = picture.current!,
      area = stage.current!;
    if (img.naturalWidth)
      move(
        Math.min(area.clientWidth / img.naturalWidth, area.clientHeight / img.naturalHeight),
        0,
        0,
        true,
      );
  }
  function adjust(factor: number, x = 0, y = 0) {
    const prev = zoom.current;
    const next = Math.min(64, Math.max(0.01, prev.scale * factor));
    move(next, x + ((prev.x - x) * next) / prev.scale, y + ((prev.y - y) * next) / prev.scale);
  }
  useEffect(() => {
    const modal = dialog.current!,
      area = stage.current!;
    modal.showModal();
    const observer = new ResizeObserver(() => {
      const z = zoom.current;
      if (z.fit) fit();
      else move(z.scale, z.x, z.y);
    });
    observer.observe(area);
    function wheel(event: WheelEvent) {
      event.preventDefault();
      const rect = area.getBoundingClientRect();
      const step = event.deltaMode === 0 ? (event.ctrlKey ? 0.01 : 0.002) : 0.05;
      adjust(
        Math.exp(-event.deltaY * step),
        event.clientX - rect.left - rect.width / 2,
        event.clientY - rect.top - rect.height / 2,
      );
    }
    area.addEventListener("wheel", wheel, { passive: false });
    return () => {
      observer.disconnect();
      area.removeEventListener("wheel", wheel);
      modal.close();
    };
  }, []);
  return (
    <dialog
      aria-label="Enlarged figure"
      ref={dialog}
      onCancel={close}
      onClick={(e) => {
        if (e.target === dialog.current) close();
      }}
    >
      <div className="zoom">
        <button onClick={fit}>Fit to Window</button>
        <button onClick={() => move(1, 0, 0)}>Actual Size</button>
        <button className="icon" aria-label="Zoom out" onClick={() => adjust(1 / 1.2)}>
          <Minus />
        </button>
        <output>{Math.round(scale * 100)}%</output>
        <button className="icon" aria-label="Zoom in" onClick={() => adjust(1.2)}>
          <Plus />
        </button>
        <button className="icon" aria-label="Close figure" onClick={close}>
          <X />
        </button>
      </div>
      <div
        className="stage"
        ref={stage}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { x: e.clientX - zoom.current.x, y: e.clientY - zoom.current.y };
        }}
        onPointerMove={(e) => {
          if (drag.current)
            move(zoom.current.scale, e.clientX - drag.current.x, e.clientY - drag.current.y);
        }}
        onLostPointerCapture={() => {
          drag.current = undefined;
        }}
      >
        <img src={image} ref={picture} draggable={false} onLoad={fit} alt="Enlarged figure" />
      </div>
    </dialog>
  );
}
