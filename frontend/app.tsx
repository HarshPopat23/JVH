import { createRoot } from "react-dom/client";
import {
  useState,
  useCallback,
  useMemo,
  useRef,
  useEffect,
  useLayoutEffect,
} from "react";
import { board } from "./board";
import { routeCards } from "./tree";
import {
  indexSchema,
  unpack,
  type Workspace,
  type Scope,
  type Mode,
} from "./workspace";
import { TraceView } from "./components/TraceView";
import { NavigationBar } from "./components/NavigationBar";
import { GraphView } from "./components/GraphView";
import { NodeDetails } from "./components/NodeDetails";
import { Documentation } from "./components/Documentation";
import { SourcePane, Splitter } from "./components/SourcePane";

interface Position {
  root: number;
  scope: Scope | null;
  card: number;
  action: "fit" | "reveal" | "select";
}
function initial(root: number): Position {
  return { root, scope: null, card: root, action: "fit" };
}
function App({ model }: { model: Workspace }) {
  const { nodes, graph } = model;
  const view = useRef<ReturnType<typeof board> | null>(null);
  const [position, setPosition] = useState(() => initial(0));
  const { root, scope, card } = position;
  const [inspecting, inspect] = useState(false),
    [source, showSource] = useState(false);
  const [sourceRequest, reveal] = useState(0);
  const [dark, setDark] = useState(
    () => matchMedia("(prefers-color-scheme:dark)").matches,
  );
  const [docs, setDocs] = useState<string | null>(null);
  const [hasBook, setBook] = useState(false);
  const [tracing, setTracing] = useState(!!model.trace);
  const mode: Mode = tracing
    ? "trace"
    : docs !== null
      ? "docs"
      : scope
        ? "scope"
        : "graph";
  const route = useMemo(
    () =>
      scope
        ? routeCards(
            model,
            scope.site,
            model.dynamic(scope.site)!,
            scope.choice,
          )
        : [],
    [scope, model],
  );
  const selected = scope
    ? route[card < 0 ? route.length - 2 : card].node
    : card;
  const onPick = useRef<(id: number) => void>(() => {});
  const reset = useCallback((id: number) => {
    setPosition(initial(id));
    inspect(false);
    setDocs(null);
  }, []);
  function jump(id: number, details = true) {
    setTracing(false);
    let p = id;
    while (p >= 0 && p !== root) p = graph[p].parent;
    setPosition({
      root: p < 0 ? model.files[nodes[id].file].root : root,
      scope: null,
      card: id,
      action: "reveal",
    });
    inspect(details);
    setDocs(null);
  }
  function explore(site: number, choice = 0) {
    setTracing(false);
    if (!model.dynamic(site)?.choices.length) return;
    setPosition({ root, scope: { site, choice }, card: -1, action: "reveal" });
    inspect(true);
    setDocs(null);
  }
  function pick(i: number) {
    if (!scope && graph[i].link) {
      jump(graph[i].node);
      return;
    }
    setPosition({ ...position, card: i, action: scope ? "reveal" : "select" });
    inspect(true);
  }
  function book(target = "") {
    setBook(true);
    setDocs(target);
  }
  function tab(next: Mode) {
    setTracing(next === "trace");
    if (next === "trace") {
      setDocs(null);
      return;
    }
    if (next === "docs") book();
    else if (next === "graph") {
      if (scope) jump(selected);
      else setDocs(null);
    } else if (scope) setDocs(null);
    else
      explore(
        model.dynamic(selected)?.choices.length ? selected : model.siteIds[0],
      );
  }
  const highlight = useCallback(
    (hits: Set<number>) => view.current?.highlight(hits),
    [],
  );
  useLayoutEffect(() => {
    onPick.current = pick;
  });
  useLayoutEffect(() => {
    const renderer = board((i) => onPick.current(i));
    view.current = renderer;
    return () => renderer.destroy();
  }, []);
  useLayoutEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    view.current!.paint();
  }, [dark]);
  // Reuse layout and expansion state across ordinary node selections.
  const current = useRef<Position | null>(null);
  useLayoutEffect(() => {
    const b = view.current!,
      prev = current.current;
    current.current = position;
    if (scope) {
      if (scope !== prev?.scope) {
        const focus = route.length - 2;
        b.show(
          route,
          0,
          new Set(route.map((_, i) => i)),
          route.length > 4 ? focus : -1,
        );
        b.select(focus);
      } else b.reveal(card);
      return;
    }
    if (
      !prev ||
      prev.scope ||
      prev.root !== root ||
      position.action === "fit"
    ) {
      const open = new Set([
        root,
        ...graph[root].children.filter(
          (i) => !graph[i].group && graph[i].children.length <= 4,
        ),
      ]);
      b.show(graph, root, open);
    }
    if (position.action === "reveal") b.reveal(card);
    else if (position.action === "select") b.select(card);
  }, [position, card, root, scope, graph, route]);
  useEffect(() => {
    function close(e: KeyboardEvent) {
      if (e.key === "Escape") inspect(false);
    }
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, []);
  function revealSource() {
    showSource(true);
    if (innerWidth <= 1100) inspect(false);
    reveal((i) => i + 1);
  }
  return (
    <>
      <NavigationBar
        model={model}
        mode={mode}
        dark={dark}
        theme={() => setDark(!dark)}
        tab={tab}
        choose={(id) => (scope ? explore(id) : jump(id))}
        highlight={highlight}
      />
      {model.trace && (
        <TraceView
          model={model}
          visible={tracing}
          jump={jump}
          explore={explore}
        />
      )}
      <main id="work" hidden={mode === "docs" || tracing}>
        {source && (
          <>
            <SourcePane
              request={sourceRequest}
              model={model}
              id={selected}
              select={(id) => jump(id, false)}
              hide={() => showSource(false)}
            />
            <Splitter />
          </>
        )}
        <GraphView
          model={model}
          root={root}
          reset={reset}
          scope={scope}
          choose={(i) => explore(scope!.site, i)}
          inspecting={inspecting}
          toggle={() => inspect(!inspecting)}
          source={source}
          showSource={revealSource}
          exportView={() => view.current!.exportPNG()}
          diagnostics={() => inspect(true)}
        />
        {inspecting && (
          <NodeDetails
            key={selected + "-" + scope?.site + "-" + scope?.choice}
            model={model}
            id={selected}
            scope={scope}
            route={route}
            jump={jump}
            step={pick}
            explore={explore}
            close={() => inspect(false)}
            docs={() => book(nodes[selected].id)}
            source={revealSource}
          />
        )}
      </main>
      {hasBook && (
        <Documentation
          model={model}
          visible={mode === "docs"}
          target={docs ?? ""}
        />
      )}
    </>
  );
}
const mount = document.getElementById("app")!;
unpack("data")
  .then((text) => {
    const model = indexSchema(JSON.parse(text));
    createRoot(mount).render(<App model={model} />);
  })
  .catch((e) => {
    mount.textContent = "Unable to open schema. " + e.message;
  });
