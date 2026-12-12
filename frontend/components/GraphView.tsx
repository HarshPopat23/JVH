import { memo } from "react";
import {
  Plus,
  Minus,
  Scan,
  PanelLeftOpen,
  PanelRight,
  Download,
  House,
  Layers,
  Waypoints,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import type { Scope, Workspace } from "../workspace";

interface Props {
  model: Workspace;
  root: number;
  scope: Scope | null;
  inspecting: boolean;
  source: boolean;
  reset: (id: number) => void;
  choose: (index: number) => void;
  toggle: () => void;
  showSource: () => void;
  exportView: () => void;
  diagnostics: () => void;
}

const ResourcePicker = memo(function ResourcePicker({
  model,
  root,
  reset,
}: Pick<Props, "model" | "root" | "reset">) {
  return (
    <>
      <Layers />
      <select
        id="resource"
        aria-label="Jump to resource"
        value={root}
        onChange={(e) => reset(Number(e.target.value))}
      >
        {model.resources.map((i) => (
          <option key={i} value={i}>
            {model.nodes[i].name} · {model.nodes[i].uri}
          </option>
        ))}
      </select>
    </>
  );
});

// The renderer owns these canvas layers and the visible card labels.
const Canvas = memo(function Canvas() {
  return (
    <div
      id="board"
      tabIndex={0}
      role="region"
      aria-label="Schema graph. Drag or use arrow keys to pan. Use plus and minus to zoom."
    >
      <canvas id="arrows" />
      <canvas id="gpu" />
      <div id="cards" />
      <div id="legend">
        <span>Structure</span>
        <span>Reference</span>
        <span>Dynamic</span>
        <span>Cycle</span>
      </div>
      <div id="tools">
        <button id="minus" aria-label="Zoom out" title="Zoom out">
          <Minus />
        </button>
        <button id="zoom" title="Reset zoom to 100%">
          100%
        </button>
        <button id="plus" aria-label="Zoom in" title="Zoom in">
          <Plus />
        </button>
        <button id="fit" aria-label="Fit graph" title="Fit graph">
          <Scan />
        </button>
      </div>
      <canvas
        id="map"
        aria-label="Minimap. Click to pan."
        width="320"
        height="196"
      />
    </div>
  );
});
export function GraphView({
  model,
  scope,
  root,
  reset,
  choose,
  source,
  showSource,
  toggle,
  inspecting,
  exportView,
  diagnostics,
}: Props) {
  return (
    <section id="graphView" aria-label="Visualization">
      <div className="toolbar">
        {!source && (
          <button
            onClick={showSource}
            title="Show source"
            aria-label="Show source"
          >
            <PanelLeftOpen />
          </button>
        )}
        {scope ? (
          <>
            <Waypoints />
            <select
              id="context"
              value={scope.choice}
              aria-label="Choose dynamic context"
              onChange={(e) => choose(Number(e.target.value))}
            >
              {model.dynamic(scope.site)!.choices.map(([num, target], i) => (
                <option key={num} title={model.address(target)} value={i}>
                  Path {num} · {model.label(target)}
                </option>
              ))}
            </select>
          </>
        ) : (
          <ResourcePicker model={model} root={root} reset={reset} />
        )}
        <button
          id="home"
          title="Return to root"
          aria-label="Root"
          onClick={() => reset(0)}
        >
          <House />
          <span>Root</span>
        </button>
        <button
          id="export"
          title="Export visible graph as PNG"
          aria-label="Export graph as PNG"
          onClick={exportView}
        >
          <Download />
          <span>Export</span>
        </button>
        <button
          id="panel"
          title="Node details"
          aria-label="Inspector"
          aria-pressed={inspecting}
          onClick={toggle}
        >
          <PanelRight />
        </button>
      </div>
      <Canvas />
      <div className="status">
        <span id="count">{model.nodes.length.toLocaleString()} schemas</span>
        <span>{model.siteIds.length.toLocaleString()} dynamic sites</span>
        {model.diagnostics.length ? (
          <button className="warn" onClick={diagnostics}>
            <TriangleAlert />
            {model.diagnostics.length} diagnostics
          </button>
        ) : (
          <span className="local">
            <ShieldCheck />
            Offline
          </span>
        )}
      </div>
    </section>
  );
}
