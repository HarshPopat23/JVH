import { useState, useEffect, useRef, useMemo } from "react";
import {
  Search,
  ChevronUp,
  ChevronDown,
  Moon,
  Sun,
  Maximize,
  Minimize,
  Network,
  BookOpen,
  Waypoints,
  Activity,
  Braces,
} from "lucide-react";
import type { Mode, Workspace } from "../workspace";

interface Props {
  model: Workspace;
  mode: Mode;
  dark: boolean;
  theme: () => void;
  tab: (mode: Mode) => void;
  choose: (id: number) => void;
  highlight: (hits: Set<number>) => void;
}

function NodeSearch({ model, mode, choose, highlight }: Props) {
  const [text, setText] = useState(""),
    [cursor, setCursor] = useState(0),
    [open, setOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const matches = useMemo(() => {
    const term = text.toLowerCase().trim();
    return term
      ? (mode === "scope" ? model.siteIds : model.all).filter((i) =>
          model.search[i].includes(term),
        )
      : [];
  }, [model, mode, text]);
  useEffect(() => {
    highlight(new Set(matches));
  }, [matches, highlight]);
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (
        e.key === "/" &&
        !e.ctrlKey &&
        !e.metaKey &&
        !e.altKey &&
        e.target !== input.current
      ) {
        e.preventDefault();
        input.current?.focus();
        input.current?.select();
      }
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, []);
  function move(delta: number, commit: boolean) {
    if (!matches.length) return;
    const at = (cursor + delta + matches.length) % matches.length;
    setCursor(at);
    setOpen(!commit);
    if (commit) choose(matches[at]);
  }
  const start = Math.floor(cursor / 8) * 8;
  return (
    <div
      id="find"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <Search size={15} />
      <input
        ref={input}
        id="query"
        aria-label="Search schema"
        placeholder={
          mode === "scope"
            ? "Find dynamic references…"
            : "Search nodes and paths…"
        }
        type="search"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setCursor(0);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            e.stopPropagation();
            setText("");
            setCursor(0);
            input.current?.blur();
          }
          if (e.key === "Enter") {
            e.preventDefault();
            move(e.shiftKey ? -1 : open ? 0 : 1, true);
          }
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            move(e.key === "ArrowUp" ? -1 : 1, false);
          }
        }}
      />
      {text ? (
        <>
          <small role="status">
            {matches.length ? cursor + 1 : 0}/{matches.length}
          </small>
          <button
            title="Previous match"
            aria-label="Previous match"
            disabled={!matches.length}
            onClick={() => move(-1, true)}
          >
            <ChevronUp />
          </button>
          <button
            title="Next match"
            aria-label="Next match"
            disabled={!matches.length}
            onClick={() => move(1, true)}
          >
            <ChevronDown />
          </button>
        </>
      ) : (
        <kbd>/</kbd>
      )}
      {open && text && (
        <div id="results">
          {!matches.length && <small>No matches</small>}
          {matches.slice(start, start + 8).map((id, i) => (
            <button
              key={id}
              className={cursor === i + start ? "active" : ""}
              title={model.address(id)}
              onClick={() => move(start + i - cursor, true)}
            >
              {model.nodes[id].path} · {model.nodes[id].kind}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
export function NavigationBar(props: Props) {
  const { mode, tab, theme, dark, model } = props;
  const [full, setFull] = useState(false);
  useEffect(() => {
    const sync = () => setFull(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);
  return (
    <header className={model.trace ? "with-trace" : ""}>
      <div className="brand">
        <span>
          <Braces size={24} />
        </span>
        <div>
          JVH<small>JSON Schema</small>
        </div>
      </div>
      <nav aria-label="Views">
        <button
          id="graph"
          aria-pressed={mode === "graph"}
          onClick={() => tab("graph")}
        >
          <Network />
          Graph
        </button>
        <button
          id="scope"
          aria-pressed={mode === "scope"}
          title={
            model.siteIds.length
              ? "Explore dynamic contexts"
              : "No resolved dynamic contexts"
          }
          disabled={!model.siteIds.length}
          onClick={() => tab("scope")}
        >
          <Waypoints />
          Dynamic scope
        </button>
        {model.trace && (
          <button
            id="trace"
            aria-pressed={mode === "trace"}
            onClick={() => tab("trace")}
          >
            <Activity />
            Trace
          </button>
        )}
        <button
          id="docs"
          aria-pressed={mode === "docs"}
          onClick={() => tab("docs")}
        >
          <BookOpen />
          Documentation
        </button>
      </nav>
      {mode !== "docs" && mode !== "trace" && (
        <NodeSearch key={mode} {...props} />
      )}
      <div className="actions">
        <button
          id="theme"
          title="Toggle theme"
          aria-label="Toggle dark mode"
          aria-pressed={dark}
          onClick={theme}
        >
          {dark ? <Sun /> : <Moon />}
        </button>
        {document.fullscreenEnabled && (
          <button
            id="fullscreen"
            title="Toggle fullscreen"
            aria-label="Toggle fullscreen"
            onClick={() =>
              full
                ? document.exitFullscreen()
                : document.documentElement.requestFullscreen()
            }
          >
            {full ? <Minimize /> : <Maximize />}
          </button>
        )}
      </div>
    </header>
  );
}
