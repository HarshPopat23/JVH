import { board } from "./board";
import { tree, routeCards } from "./tree";
import type { Data, Card } from "./types";

const get = <T extends HTMLElement = HTMLElement>(id: string) =>
  document.getElementById(id) as T;
const inspect = get("inspect"),
  panel = get("panel"),
  loading = get("loading");
const main = document.querySelector("main")!,
  reader = get<HTMLIFrameElement>("reader");
const query = get<HTMLInputElement>("query"),
  results = get("results");
const context = get<HTMLSelectElement>("context"),
  resources = get<HTMLSelectElement>("resource");
function elem<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text: string,
  cls = "",
) {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  return node;
}
function button(label: string, run: () => void) {
  const b = elem("button", label);
  b.onclick = run;
  return b;
}
async function unpack(id: string) {
  const binary = atob(get(id).textContent!);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  const stream = new Blob([bytes])
    .stream()
    .pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).text();
}
function showPanel(show: boolean) {
  inspect.hidden = !show;
  panel.setAttribute("aria-pressed", String(show));
}
panel.onclick = () => showPanel(inspect.hidden);
get("theme").onclick = () => {
  const dark = document.documentElement.classList.toggle("dark");
  get("theme").textContent = dark ? "☀" : "☾";
  reader.style.filter = dark ? "invert(.92) hue-rotate(180deg)" : "";
};
async function run() {
  const data: Data = JSON.parse(await unpack("data"));
  const nodes = data.nodes,
    graph = tree(data);
  const dynamic = (id: number) =>
    nodes[id].refs.find((r) => r.key === "$dynamicRef");
  const sites = nodes
    .map((_, i) => i)
    .filter((i) => dynamic(i)?.choices.length);
  const compact = () => matchMedia("(max-width:840px)").matches;
  let mode = "graph",
    selected = 0,
    site = sites[0],
    choice = 0,
    route: Card[] = [],
    root = 0;
  let open = new Set<number>();
  const view = board(pick);
  get("theme").addEventListener("click", view.paint);
  const address = (i: number) => nodes[i].uri + "#" + nodes[i].relative;
  const label = (i: number) =>
    nodes[i].uri.split("/").pop() + "#" + nodes[i].relative;
  function pick(id: number) {
    if (mode === "scope") {
      selected = route[id].node;
      view.reveal(id);
    } else {
      if (graph[id].link) {
        jump(graph[id].node);
        return;
      }
      selected = id;
      view.select(id);
    }
    details();
    showPanel(true);
  }
  function switchTab(next: string) {
    if (book && next !== "docs") loading.hidden = true;
    mode = next;
    main.hidden = mode === "docs";
    reader.hidden = !main.hidden;
    for (const id of ["docs", "graph", "scope"])
      get(id).setAttribute("aria-pressed", String(mode === id));
    context.hidden = mode !== "scope";
    resources.hidden = mode === "scope";
    query.placeholder =
      mode === "scope"
        ? "Find a dynamic reference site"
        : "Find a field, path or keyword";
    get("count").textContent =
      mode === "scope"
        ? sites.length.toLocaleString() + " dynamic sites"
        : nodes.length.toLocaleString() + " schemas";
    query.value = "";
    found = [];
    results.hidden = true;
    view.highlight(new Set());
  }
  let book: Promise<void> | undefined;
  async function docs(id?: number) {
    switchTab("docs");
    if (!book) {
      loading.hidden = false;
      loading.textContent = "Opening documentation…";
      book = unpack("book").then(
        (text) =>
          new Promise<void>((resolve) => {
            reader.onload = () => {
              // Fragment links in srcdoc resolve against the outer file. Keep them
              // inside the book and use its existing hashchange navigation.
              reader.contentDocument!.addEventListener("click", (event) => {
                const link = (event.target as Element).closest('a[href^="#"]');
                if (!link) return;
                event.preventDefault();
                reader.contentWindow!.location.hash =
                  link.getAttribute("href")!;
              });
              loading.hidden = true;
              resolve();
            };
            reader.srcdoc = text;
          }),
      );
    }
    await book;
    if (id !== undefined) {
      const el = reader.contentDocument?.getElementById(nodes[id].id);
      if (!el || mode !== "docs") return;
      for (let p: HTMLElement | null = el; p; p = p.parentElement)
        if (p.tagName === "DETAILS") (p as HTMLDetailsElement).open = true;
      el.scrollIntoView({ block: "start" });
    }
  }
  function start(index: number) {
    root = index;
    selected = root;
    open = new Set([
      root,
      ...graph[root].children.filter(
        (i) => !graph[i].group && graph[i].children.length <= 4,
      ),
    ]);
    resources.value = String(root);
    view.show(graph, root, open);
    details();
  }
  function jump(id: number) {
    if (mode !== "graph") {
      switchTab("graph");
      view.show(graph, root, open);
    }
    const fileRoot = data.files[nodes[id].file].root;
    let p = id;
    while (p >= 0 && p !== root) p = graph[p].parent;
    if (p < 0) start(fileRoot);
    selected = id;
    view.reveal(id);
    details();
    showPanel(!compact());
  }
  function scope(id: number, index = 0) {
    const ref = dynamic(id);
    if (!ref?.choices.length) return;
    switchTab("scope");
    site = id;
    choice = index;
    selected = id;
    context.replaceChildren();
    ref.choices.forEach(([num, target], i) => {
      const option = new Option(
        "Path " + num + " · " + label(target),
        String(i),
      );
      option.title = address(target);
      context.add(option);
    });
    context.value = String(choice);
    route = routeCards(data, id, ref, choice);
    const focus = route.length - 2;
    view.show(
      route,
      0,
      new Set(route.map((_, i) => i)),
      route.length > 5 ? focus : -1,
    );
    view.select(focus);
    details();
  }
  context.onchange = () => scope(site, Number(context.value));
  get("graph").onclick = () => jump(selected);
  get("docs").onclick = () => docs();
  get("scope").onclick = () => {
    scope(dynamic(selected)?.choices.length ? selected : site);
    showPanel(!compact());
  };
  if (!sites.length) {
    get("scope").setAttribute("disabled", "");
    get("scope").title = "No reachable dynamic sites with resolved contexts";
  }
  get("home").onclick = () => {
    switchTab("graph");
    start(0);
  };
  nodes.forEach((n, i) => {
    if (!n.relative)
      resources.add(new Option(n.name + " · " + n.uri, String(i)));
  });
  resources.onchange = () => start(Number(resources.value));

  function details() {
    const id = selected,
      n = nodes[id],
      file = data.files[n.file];
    inspect.replaceChildren();
    const top = elem("div", "", "row");
    const close = button("×", () => showPanel(false));
    close.setAttribute("aria-label", "Close inspector");
    top.append(
      elem("span", "NODE INSPECTOR", "badge"),
      button("View docs", () => docs(id)),
      close,
    );
    inspect.append(top);
    if (data.diagnostics.length) {
      const warnings = elem("details", "");
      warnings.append(
        elem(
          "summary",
          data.diagnostics.length +
            " diagnostics" +
            (data.complete === false ? " · discovery incomplete" : ""),
        ),
      );
      for (const text of data.diagnostics) warnings.append(elem("p", text));
      inspect.append(warnings);
    }
    if (mode === "scope") {
      const ref = dynamic(site)!,
        [number, target] = ref.choices[choice];
      const bindings = data.scopes[data.routes[number - 1][4]];
      inspect.append(
        elem("h3", "Dynamic scope · path " + number),
        elem("code", nodes[site].path + " → " + ref.literal),
        elem(
          "p",
          "Possible schema path. Actual evaluation depends on the instance.",
        ),
        elem("h3", "Selected target"),
        button(address(target), () => jump(target)),
      );
      const reason = !ref.dynamic
        ? "The initial target is static, so the path cannot change it."
        : target !== ref.initial
          ? "The outermost binding of “" +
            ref.dynamic +
            "” on this path overrides the initial target."
          : "No earlier binding redirects “" +
            ref.dynamic +
            "” on this path. The initial target applies.";
      inspect.append(elem("p", reason));
      const bound = elem("details", "");
      bound.append(
        elem("summary", "Active bindings (" + bindings.length + ")"),
      );
      for (const [name, v] of bindings)
        bound.append(
          v === null
            ? elem("p", name + " · ambiguous")
            : button(name + " → " + label(v), () => jump(v)),
        );
      const hops = elem("details", "");
      hops.append(elem("summary", "Ordered path (" + route.length + ")"));
      hops.ontoggle = () => {
        if (hops.open && hops.childElementCount === 1)
          route.forEach((step, i) =>
            hops.append(
              button(
                i + 1 + " · " + step.subtitle + " · " + label(step.node),
                () => pick(i),
              ),
            ),
          );
      };
      inspect.append(bound, hops);
    }
    const badges = elem("div", "", "row");
    badges.append(elem("span", n.kind, "badge type"));
    if (n.required !== null)
      badges.append(
        elem("span", n.required ? "Required" : "Optional", "badge"),
      );
    inspect.append(
      elem("h2", n.name || '""'),
      badges,
      elem("span", address(id), "crumb"),
    );
    if (n.title && n.title !== n.name) inspect.append(elem("p", n.title));
    if (n.description) inspect.append(elem("p", n.description));
    if (n.pointer) {
      let parent = graph[id].parent;
      while (parent >= 0 && graph[parent].group) parent = graph[parent].parent;
      if (parent >= 0)
        inspect.append(button("← " + graph[parent].label, () => jump(parent)));
    }
    const source = elem("details", ""),
      code = elem("pre", "");
    code.id = "source";
    const [first, last] = n.lines;
    source.append(
      elem(
        "summary",
        file.name + " · L" + first + (last !== first ? "–" + last : ""),
      ),
    );
    const controls = elem("div", "", "row");
    let page = Math.max(1, first - 2);
    function paintSource() {
      code.replaceChildren();
      for (let i = page; i < page + 50 && i <= file.text.length; i++) {
        code.append(
          elem(
            "span",
            i + "  " + file.text[i - 1],
            i >= first && i <= last ? "selected" : "",
          ),
        );
      }
      code.scrollTop = 0;
      controls.replaceChildren(
        button("Previous", () => {
          page = Math.max(1, page - 50);
          paintSource();
        }),
        button("Selection", () => {
          page = Math.max(1, first - 2);
          paintSource();
        }),
        button("Next", () => {
          if (page + 50 <= file.text.length) page += 50;
          paintSource();
        }),
      );
    }
    source.ontoggle = () => {
      if (source.open) paintSource();
    };
    source.append(controls, code);
    inspect.append(source);
    if (n.refs.length) inspect.append(elem("h3", "References"));
    for (const ref of n.refs) {
      const initial = ref.initial;
      inspect.append(elem("code", ref.key + " " + ref.literal));
      if (initial === null) {
        inspect.append(elem("p", ref.error));
        continue;
      }
      inspect.append(
        elem(
          "p",
          ref.dynamic
            ? "The outermost matching dynamic anchor can replace the initial target."
            : "This reference keeps its initial target.",
        ),
        button("Initial → " + address(initial), () => jump(initial)),
      );
      if (ref.choices.length) {
        const choices = elem("div", "", "row");
        choices.append(
          button("Explore " + ref.choices.length + " contexts →", () =>
            scope(id),
          ),
        );
        inspect.append(choices);
      } else if (ref.key === "$dynamicRef")
        inspect.append(
          elem("p", "No reachable path found from the selected entries."),
        );
    }
    if (n.notes.length || n.groups.length)
      inspect.append(elem("h3", "Keyword explanations"));
    for (const [key, meaning, value, status] of n.notes) {
      const rule = elem("div", "", "rule");
      const trigger = button(key, () => {
        const p = rule.querySelector("p")!;
        p.hidden = !p.hidden;
      });
      rule.append(
        trigger,
        elem("p", meaning + (status === "Explained" ? "" : " · " + status)),
        elem("code", value),
      );
      inspect.append(rule);
    }
    for (const [key, meaning, kids] of n.groups) {
      const group = elem("details", "");
      group.append(
        elem("summary", key + " · " + kids.length),
        elem("p", meaning),
      );
      group.ontoggle = () => {
        if (group.open && group.childElementCount === 2)
          for (const kid of kids)
            group.append(button(nodes[kid].name, () => jump(kid)));
      };
      inspect.append(group);
    }
    inspect.scrollTop = 0;
  }

  const search = nodes.map((n) =>
    [
      n.name,
      n.title,
      n.path,
      n.pointer,
      n.kind,
      n.description,
      n.uri,
      ...n.notes.map((v) => v[0]),
      ...n.refs.flatMap((r) => [r.key, r.literal]),
      ...n.groups.map((g) => g[0]),
    ]
      .join(" ")
      .toLowerCase(),
  );
  const all = nodes.map((_, i) => i);
  let found: number[] = [],
    cursor = 0;
  function choose(id: number) {
    results.hidden = true;
    query.blur();
    if (mode === "scope") scope(id);
    else jump(id);
  }
  function list() {
    results.replaceChildren(
      elem("small", found.length.toLocaleString() + " matches"),
    );
    const start = Math.floor(cursor / 10) * 10;
    found.slice(start, start + 10).forEach((id, i) => {
      const n = nodes[id],
        b = button(n.path + " · " + n.kind, () => choose(id));
      b.title = address(id);
      if (start + i === cursor) b.className = "active";
      results.append(b);
    });
    results.hidden = !query.value;
  }
  query.onfocus = () => {
    if (query.value && found.length) list();
  };
  query.oninput = () => {
    const q = query.value.trim().toLowerCase();
    found = q
      ? (mode === "scope" ? sites : all).filter((i) => search[i].includes(q))
      : [];
    cursor = 0;
    view.highlight(new Set(found));
    list();
  };
  query.onkeydown = (e) => {
    if (e.key === "Escape") {
      query.value = "";
      found = [];
      results.hidden = true;
      view.highlight(new Set());
      query.blur();
    }
    if (!found.length) return;
    if (e.key === "Enter") choose(found[cursor]);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      cursor =
        (cursor + (e.key === "ArrowUp" ? -1 : 1) + found.length) % found.length;
      list();
    }
  };
  document.addEventListener("pointerdown", (e) => {
    if (!get("find").contains(e.target as Node)) results.hidden = true;
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && mode !== "docs" && e.target !== query) {
      e.preventDefault();
      query.focus();
      query.select();
    }
  });
  loading.hidden = true;
  switchTab("graph");
  showPanel(!compact());
  start(0);
}
run().catch((err) => {
  loading.textContent = "Could not load the explorer. " + err.message;
  console.error(err);
});
