import { useState, type ReactNode } from "react";
import { X, BookOpen, ArrowUp, LocateFixed } from "lucide-react";
import { CopyButton } from "./CopyButton";
import type { Workspace, Scope } from "../workspace";
import type { Card } from "../types";

interface Props {
  model: Workspace;
  id: number;
  scope: Scope | null;
  route: Card[];
  jump: (id: number) => void;
  step: (id: number) => void;
  explore: (id: number) => void;
  close: () => void;
  docs: () => void;
  source: () => void;
}
function Fold({ label, body }: { label: string; body: () => ReactNode }) {
  const [open, toggle] = useState(false);
  return (
    <details onToggle={(e) => toggle(e.currentTarget.open)}>
      <summary>{label}</summary>
      {open && body()}
    </details>
  );
}
function ContextDetails({ model, scope, route, jump, step }: Props) {
  if (!scope) return null;
  const { nodes, address, label, dynamic } = model;
  const ref = dynamic(scope.site)!,
    [number, target] = ref.choices[scope.choice];
  const bindings = model.scopes[model.routes[number - 1][4]];
  const reason = !ref.dynamic
    ? "The initial target is static."
    : target !== ref.initial
      ? "The outermost binding of “" +
        ref.dynamic +
        "” overrides the initial target."
      : "No earlier binding redirects “" +
        ref.dynamic +
        "”. The initial target applies.";
  return (
    <>
      <h3>Dynamic scope · path {number}</h3>
      <code>
        {nodes[scope.site].path} → {ref.literal}
      </code>
      <p>Possible schema path. Actual evaluation depends on the instance.</p>
      <h3>Selected target</h3>
      <button onClick={() => jump(target)}>{address(target)}</button>
      <p>{reason}</p>
      <Fold
        label={"Active bindings (" + bindings.length + ")"}
        body={() =>
          bindings.map(([name, v]) =>
            v === null ? (
              <p key={name}>{name} · ambiguous</p>
            ) : (
              <button key={name} onClick={() => jump(v)}>
                {name} → {label(v)}
              </button>
            ),
          )
        }
      />
      <Fold
        label={"Ordered path (" + route.length + ")"}
        body={() =>
          route.map((card, i) => (
            <button key={i} onClick={() => step(i)}>
              {i + 1} · {card.subtitle} · {label(card.node)}
            </button>
          ))
        }
      />
    </>
  );
}
export function NodeDetails(props: Props) {
  const { model, id, jump, explore, close, docs, source } = props;
  const { nodes, address, diagnostics } = model;
  const n = nodes[id],
    parent = model.parent(id),
    [first, last] = n.lines;
  return (
    <aside id="inspect" aria-label="Node inspector">
      <div className="row head">
        <strong>Node details</strong>
        <button onClick={docs}>
          <BookOpen />
          View docs
        </button>
        <button
          aria-label="Close inspector"
          title="Close inspector"
          onClick={close}
        >
          <X />
        </button>
      </div>
      {diagnostics.length > 0 && (
        <Fold
          label={
            diagnostics.length +
            " diagnostics" +
            (model.complete === false ? " · incomplete" : "")
          }
          body={() => diagnostics.map((text, i) => <p key={i}>{text}</p>)}
        />
      )}
      <ContextDetails {...props} />
      <h2>{n.name || '""'}</h2>
      <div className="row">
        <span className="badge type">{n.kind}</span>
        {n.required !== null && (
          <span className="badge">{n.required ? "Required" : "Optional"}</span>
        )}
      </div>
      <div className="row address">
        <span className="crumb">{address(id)}</span>
        <CopyButton label="Copy schema URI" text={() => address(id)} />
      </div>
      {n.title && n.title !== n.name && <p>{n.title}</p>}
      {n.description && <p>{n.description}</p>}
      {parent >= 0 && (
        <button onClick={() => jump(parent)} aria-label="Go to parent node">
          <ArrowUp />
          {nodes[parent].name}
        </button>
      )}
      <button onClick={source} className="location">
        <LocateFixed />
        {model.files[n.file].name} · L{first}
        {last !== first ? "–" + last : ""}
      </button>
      {n.refs.length > 0 && <h3>References</h3>}
      {n.refs.map((r) => (
        <div key={r.key}>
          <code>
            {r.key} {r.literal}
          </code>
          {r.initial === null ? (
            <p>{r.error}</p>
          ) : (
            <>
              <p>
                {r.dynamic
                  ? r.key === "$recursiveRef"
                    ? "The target follows the contiguous chain of resources with recursive anchors."
                    : "The outermost matching dynamic anchor can replace the initial target."
                  : "This reference keeps its initial target."}
              </p>
              <button onClick={() => jump(r.initial!)}>
                Initial → {address(r.initial)}
              </button>
              {r.choices.length ? (
                <button className="primaryAction" onClick={() => explore(id)}>
                  Explore {r.choices.length}{" "}
                  {r.choices.length === 1 ? "context" : "contexts"} →
                </button>
              ) : (
                ["$dynamicRef", "$recursiveRef"].includes(r.key) && (
                  <p>No resolved paths from the selected entries.</p>
                )
              )}
            </>
          )}
        </div>
      ))}
      {(n.notes.length > 0 || n.groups.length > 0) && (
        <h3>Keyword explanations</h3>
      )}
      {n.notes.map(([key, meaning, value, status]) => (
        <details open className="rule" key={key}>
          <summary>{key}</summary>
          <p>
            {meaning}
            {status !== "Explained" && " · " + status}
          </p>
          <code>{value}</code>
        </details>
      ))}
      {n.groups.map(([key, meaning, kids]) => (
        <Fold
          key={key}
          label={key + " · " + kids.length}
          body={() => (
            <>
              <p>{meaning}</p>
              {kids.map((k) => (
                <button key={k} onClick={() => jump(k)}>
                  {nodes[k].name} →
                </button>
              ))}
            </>
          )}
        />
      ))}
    </aside>
  );
}
