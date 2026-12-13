import { useMemo, useState, useRef, useLayoutEffect } from "react";
import {
  CheckCircle2,
  CircleX,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Waypoints,
} from "lucide-react";
import type { Workspace } from "../workspace";

interface Props {
  model: Workspace;
  visible: boolean;
  jump: (id: number) => void;
  explore: (site: number, choice: number) => void;
}
const PAGE = 60;
const filters = [
  "All visits",
  "Dynamic references",
  "Decisions",
  "Failed visits",
] as const;
type Filter = (typeof filters)[number];

export function TraceView({ model, visible, jump, explore }: Props) {
  const trace = model.trace!;
  const { steps, valid } = trace;
  const { nodes, address } = model;
  const dynamic = useMemo(
    () =>
      steps.filter((s) => ["$dynamicRef", "$recursiveRef"].includes(s.via))
        .length,
    [steps],
  );
  const children = useMemo(() => {
    const links = new Map<number, number[]>();
    steps.forEach(({ parent }, i) => {
      if (parent === null) return;
      if (!links.has(parent)) links.set(parent, []);
      links.get(parent)!.push(i);
    });
    return links;
  }, [steps]);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>(
    dynamic ? "Dynamic references" : "All visits",
  );
  const [cursor, setCursor] = useState(0);
  const list = useRef<HTMLDivElement>(null);
  const detail = useRef<HTMLDivElement>(null);
  const hits = useMemo(() => {
    const result: number[] = [];
    const term = query.trim().toLowerCase();
    steps.forEach((s, i) => {
      if (
        filter === "Dynamic references" &&
        !["$dynamicRef", "$recursiveRef"].includes(s.via)
      )
        return;
      if (filter === "Decisions" && !s.decisions.length) return;
      if (filter === "Failed visits" && !s.failure) return;
      const n = nodes[s.node];
      if (
        term &&
        ![
          s.pointer,
          n.path,
          n.uri,
          s.via,
          s.failure,
          ...s.checks,
          ...s.decisions,
        ].some((t) => t.toLowerCase().includes(term))
      )
        return;
      result.push(i);
    });
    return result;
  }, [steps, filter, query, nodes]);
  const start = Math.floor(cursor / PAGE) * PAGE;
  const index = hits[cursor];
  useLayoutEffect(() => {
    if (list.current) list.current.scrollTop = 0;
  }, [start, query, filter]);
  useLayoutEffect(() => {
    if (detail.current) detail.current.scrollTop = 0;
  }, [index]);
  if (!visible) return null;
  const step = steps[index];
  const chain: number[] = [];
  for (let i: number | null = index; i != null; i = steps[i].parent)
    chain.push(i);
  const from = step?.parent == null ? null : steps[step.parent];
  const ref = from && nodes[from.node].refs.find((r) => r.key === step.via);
  // A static path is representative. The parent links above retain the actual
  // sequence even when multiple executions share the same dynamic bindings.
  const choice =
    ref && from
      ? ref.choices.findIndex(
          ([num, target]) =>
            target === step.node && model.routes[num - 1][4] === from.scope,
        )
      : -1;
  const node = step && nodes[step.node];
  const reason = node?.notes.find(([key]) => key === step.failure);
  const direct = children.get(index) ?? [];
  const failures = direct.filter(
    (i) => steps[i].failure && steps[i].via === step.failure,
  );
  const matched = direct.filter(
    (i) =>
      !steps[i].failure &&
      ["oneOf", "anyOf", "contains"].includes(steps[i].via),
  );
  function locate(i: number) {
    setQuery("");
    setFilter("All visits");
    setCursor(i);
    requestAnimationFrame(() =>
      document
        .getElementById("visit-" + i)
        ?.scrollIntoView({ block: "nearest" }),
    );
  }
  return (
    <section id="execution" aria-label="Execution trace">
      <div className="traceHeading">
        <div className={valid ? "pass" : "fail"}>
          {valid ? <CheckCircle2 /> : <CircleX />} {valid ? "Valid" : "Invalid"}
        </div>
        <strong>{trace.name}</strong>
        {trace.mode === "validator-visits" && (
          <span>Validator visits · internal annotation probes omitted</span>
        )}
        <span>
          {steps.length.toLocaleString()} visits · {dynamic.toLocaleString()}{" "}
          dynamic {dynamic === 1 ? "reference" : "references"}
        </span>
      </div>
      <div className="traceBody">
        <section className="visits">
          <div className="traceSearch">
            <input
              aria-label="Search trace"
              type="search"
              placeholder="Search instance paths, keywords or schemas"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setCursor(0);
              }}
            />
            <select
              aria-label="Filter visits"
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value as Filter);
                setCursor(0);
              }}
            >
              {filters.map((f) => (
                <option key={f}>{f}</option>
              ))}
            </select>
          </div>
          <div className="visitList" ref={list}>
            {!hits.length && <p>No visits match these filters.</p>}
            {hits.slice(start, start + PAGE).map((i, offset) => {
              const s = steps[i];
              return (
                <button
                  className="visit"
                  id={"visit-" + i}
                  key={i}
                  aria-pressed={index === i}
                  onClick={() => setCursor(start + offset)}
                >
                  <span>#{i + 1}</span>
                  <div>
                    <b>{s.pointer || "Instance root"}</b>
                    <small>
                      {s.via} → {model.label(s.node)}
                    </small>
                  </div>
                  <span className={s.failure ? "fail" : "pass"}>
                    {s.failure ? "Fail" : "Pass"}
                  </span>
                </button>
              );
            })}
          </div>
          <div className="tracePages">
            <span>
              {hits.length ? start + 1 : 0}–
              {Math.min(hits.length, start + PAGE)} of{" "}
              {hits.length.toLocaleString()}
            </span>
            <button disabled={!start} onClick={() => setCursor(start - PAGE)}>
              <ChevronLeft />
              Previous
            </button>
            <button
              disabled={start + PAGE >= hits.length}
              onClick={() => setCursor(start + PAGE)}
            >
              Next
              <ChevronRight />
            </button>
          </div>
        </section>
        <div className="visitDetails" ref={detail}>
          {step && (
            <>
              <h3>
                Visit #{index + 1} · {step.via}
              </h3>
              <h2>{step.pointer || "Instance root"}</h2>
              <p className={step.failure ? "fail" : "pass"}>
                {step.failure ? "Failed · " + step.failure : "Passed"}
              </p>
              {reason && (
                <p className="constraint">
                  {reason[1]} <code>{reason[2]}</code>
                </p>
              )}
              {failures.length > 0 && (
                <div className="failedChild">
                  <button onClick={() => locate(failures[0])}>
                    {failures.length > 1
                      ? "First failed child"
                      : "Failed child"}{" "}
                    · #{failures[0] + 1} ·{" "}
                    {steps[failures[0]].pointer || "Instance root"} ·{" "}
                    {steps[failures[0]].failure}
                  </button>
                </div>
              )}
              {step.decisions.map((s) => (
                <p key={s}>{s}</p>
              ))}
              {matched.slice(0, 10).map((i) => (
                <button className="pathStep" key={i} onClick={() => locate(i)}>
                  Matched #{i + 1} · {nodes[steps[i].node].name}
                </button>
              ))}
              {matched.length > 10 && (
                <p>{matched.length - 10} more matches in All visits</p>
              )}
              {step.checks.length > 0 && (
                <p>Assertions checked · {step.checks.join(", ")}</p>
              )}
              {ref && from && (
                <>
                  <h3>Reference site</h3>
                  <button onClick={() => jump(from.node)}>
                    {address(from.node)}
                    <ArrowUpRight />
                  </button>
                  <p>
                    {ref.key} {ref.literal}
                  </p>
                  {ref.initial !== null && ref.initial !== step.node && (
                    <p>Overrides {address(ref.initial)}</p>
                  )}
                </>
              )}
              <h3>{ref ? "Selected target" : "Evaluated schema"}</h3>
              <code>{address(step.node)}</code>
              <p>
                {model.files[node.file].name} · L{node.lines[0]}
                {node.lines[0] !== node.lines[1] ? "–" + node.lines[1] : ""}
              </p>
              <div className="row">
                <button
                  className="primaryAction"
                  onClick={() => jump(step.node)}
                >
                  View in graph
                  <ArrowUpRight />
                </button>
                {choice >= 0 && from && (
                  <button onClick={() => explore(from.node, choice)}>
                    <Waypoints />
                    Compare scopes
                  </button>
                )}
              </div>
              <h3>Execution path</h3>
              {chain.reverse().map((i) => (
                <button className="pathStep" key={i} onClick={() => locate(i)}>
                  #{i + 1} · {steps[i].via} → {nodes[steps[i].node].name}
                </button>
              ))}
            </>
          )}
          <p className="hint">
            Each visit has a local result. Failed alternatives and a false if
            test can be part of a valid execution.
          </p>
        </div>
      </div>
    </section>
  );
}
