import { useState, useMemo, useRef, useLayoutEffect } from "react";
import { FileJson, LocateFixed, PanelLeftClose } from "lucide-react";
import { CopyButton } from "./CopyButton";
import type { Workspace } from "../workspace";

const lineHeight = 22;
// Browser scroll containers clamp very large CSS heights. Window the source
// in ranges, keeping native wheel increments and absolute line numbers.
const rangeSize = 500_000;
// Each token belongs to a single JSON line. Render untrusted values as text.
function lineTokens(line: string) {
  if (line.length > 16000) return line;
  const tokens =
    /"(?:[^"\\]|\\.)*"|true|false|null|-?[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?\d+)?/g;
  let pos = 0;
  const spans = [];
  for (const m of line.matchAll(tokens)) {
    const start = m.index!,
      value = m[0];
    spans.push(line.slice(pos, start));
    pos = start + value.length;
    const kind = value.startsWith('"')
      ? /^\s*:/.test(line.slice(pos))
        ? "key"
        : "string"
      : "literal";
    spans.push(
      <span key={start} className={kind}>
        {value}
      </span>,
    );
  }
  spans.push(line.slice(pos));
  return spans;
}
interface Props {
  request: number;
  model: Workspace;
  id: number;
  select: (id: number) => void;
  hide: () => void;
}
export function SourcePane({ model, id, select, hide, request }: Props) {
  const { nodes, files } = model;
  const node = nodes[id],
    file = files[node.file],
    lines = file.text;
  const [first, last] = node.lines;
  const scroller = useRef<HTMLDivElement>(null);
  const [offset, setOffset] = useState(0);
  const end = Math.min(lines.length, offset + rangeSize);
  const [start, setStart] = useState(0),
    [count, setCount] = useState(50);
  // Root and child ranges overlap. The innermost schema owns each line.
  const owner = useMemo(() => {
    const index = new Uint32Array(lines.length).fill(file.root);
    nodes.forEach((n, i) => {
      if (n.file === node.file) index.fill(i, n.lines[0] - 1, n.lines[1]);
    });
    return index;
  }, [file, lines, nodes, node.file]);
  function scrollToLine(line: number) {
    const base = Math.floor(line / rangeSize) * rangeSize;
    const local = line - base;
    setOffset(base);
    setStart(Math.max(0, local - 6));
    setScroll(local);
  }
  const [scroll, setScroll] = useState<number | null>(0);
  function follow() {
    scrollToLine(first - 1);
  }
  useLayoutEffect(follow, [first, last, file, id, request]);
  useLayoutEffect(() => {
    if (scroll === null) return;
    const el = scroller.current!;
    el.scrollTop = Math.max(
      0,
      scroll * lineHeight - Math.min(100, el.clientHeight / 4),
    );
    el.scrollLeft = 0;
    setStart(Math.max(0, Math.floor(el.scrollTop / lineHeight) - 6));
    setScroll(null);
  }, [scroll, offset]);
  useLayoutEffect(() => {
    const el = scroller.current!;
    const resize = new ResizeObserver(() =>
      setCount(Math.ceil(el.clientHeight / lineHeight) + 14),
    );
    resize.observe(el);
    return () => resize.disconnect();
  }, []);
  const position = "L" + first + (first === last ? "" : "–" + last);
  return (
    <section id="sourcePane" aria-label="Schema source">
      <div className="toolbar">
        <FileJson />
        <b title={file.name}>{file.name}</b>
        {lines.length > rangeSize && (
          <select
            aria-label="Source line range"
            value={offset}
            onChange={(event) => scrollToLine(Number(event.target.value))}
          >
            {Array.from(
              { length: Math.ceil(lines.length / rangeSize) },
              (_, page) => {
                const base = page * rangeSize;
                return (
                  <option key={page} value={base}>
                    {base + 1}–{Math.min(lines.length, base + rangeSize)}
                  </option>
                );
              },
            )}
          </select>
        )}
        <button
          onClick={follow}
          aria-label="Reveal selected lines"
          title="Reveal selected lines"
        >
          <LocateFixed />
        </button>
        <CopyButton label="Copy source file" text={() => lines.join("\n")} />
        <button onClick={hide} aria-label="Hide source" title="Hide source">
          <PanelLeftClose />
        </button>
      </div>
      <div
        id="source"
        ref={scroller}
        tabIndex={0}
        aria-label="Read-only JSON source"
        onScroll={(e) =>
          setStart(
            Math.max(0, Math.floor(e.currentTarget.scrollTop / lineHeight) - 6),
          )
        }
      >
        <div
          style={{
            height: Math.max(0, end - offset) * lineHeight,
            paddingTop: start * lineHeight,
            width: "max-content",
            minWidth: "100%",
          }}
        >
          {lines
            .slice(offset + start, Math.min(end, offset + start + count))
            .map((line, i) => {
              const no = offset + start + i + 1;
              const chosen = no >= first && no <= last && id !== file.root;
              return (
                <div
                  key={no}
                  className={
                    "line" +
                    (chosen ? " selected" : "") +
                    (no === first ? " current" : "")
                  }
                  style={{ height: lineHeight }}
                  onClick={() => {
                    if (window.getSelection()?.isCollapsed)
                      select(owner[no - 1]);
                  }}
                >
                  <button
                    title={"Select schema at line " + no}
                    aria-label={"Select line " + no}
                    onClick={(e) => {
                      e.stopPropagation();
                      select(owner[no - 1]);
                    }}
                  >
                    {no}
                  </button>
                  <code>{lineTokens(line)}</code>
                </div>
              );
            })}
        </div>
      </div>
      <div className="status">
        <span>JSON · Read only</span>
        <button onClick={follow}>{position}</button>
      </div>
    </section>
  );
}

export function Splitter() {
  const [size, setSize] = useState(
    () =>
      parseFloat(document.documentElement.style.getPropertyValue("--split")) ||
      32,
  );
  function resize(value: number) {
    const next = Math.min(60, Math.max(20, value));
    setSize(next);
    document.documentElement.style.setProperty("--split", next + "%");
  }
  return (
    <div
      role="separator"
      aria-label="Resize source"
      aria-valuenow={Math.round(size)}
      aria-valuemin={20}
      aria-valuemax={60}
      aria-orientation="vertical"
      tabIndex={0}
      id="splitter"
      onDoubleClick={() => resize(32)}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
          e.preventDefault();
          resize(size + (e.key === "ArrowLeft" ? -3 : 3));
        }
      }}
      onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
      onPointerMove={(e) => {
        if (e.currentTarget.hasPointerCapture(e.pointerId))
          resize((100 * e.clientX) / innerWidth);
      }}
    />
  );
}
