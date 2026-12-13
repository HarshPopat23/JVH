import assert from "node:assert/strict";
import { build } from "esbuild";
const result = await build({
  entryPoints: [new URL("./tree.ts", import.meta.url).pathname],
  bundle: true,
  platform: "node",
  format: "esm",
  write: false,
});
const { tree } = await import(
  "data:text/javascript;base64," +
    Buffer.from(result.outputFiles[0].text).toString("base64")
);

const node = (name, kind) => ({
  id: name,
  file: 0,
  lines: [1, 1],
  name,
  title: name,
  kind,
  description: "Schema preview",
  required: null,
  uri: "https://example.test",
  pointer: "",
  relative: "",
  path: "",
  dialect: "",
  groups: [],
  notes: [],
  refs: [],
});
const root = node("Root", "object");
const field = node("<script>name</script>", "string");
field.notes = [["minLength", "Minimum characters", "2", "supported"]];
root.groups = [["properties", "Properties", [1]]];
root.refs = [
  {
    key: "$dynamicRef",
    literal: "#node",
    initial: 0,
    dynamic: "node",
    error: "",
    choices: [],
  },
];
const data = {
  nodes: [root, field],
  files: [],
  trace: null,
  diagnostics: [],
  complete: true,
  sites: 1,
  routes: [],
  scopes: {},
};
const cards = tree(data);
assert.equal(cards[0].tone, "object");
assert.deepEqual(
  cards[1].rows?.find(([key]) => key === "minLength"),
  ["minLength", "2"],
);
assert.deepEqual(
  cards[0].rows?.find(([key]) => key === "properties"),
  ["properties", field.name],
);
assert.deepEqual(
  cards[0].rows?.find(([key]) => key === "$dynamicRef"),
  ["$dynamicRef", "#node"],
);
assert.equal(cards[1].label, field.name);
assert.equal(cards.find((c) => c.link)?.edge, "cycle");
console.log("GRAPH_MODEL_PASSED");
const workspaceBuild = await build({
  entryPoints: [new URL("./workspace.ts", import.meta.url).pathname],
  bundle: true,
  platform: "node",
  format: "esm",
  write: false,
});
const { indexSchema } = await import(
  "data:text/javascript;base64," +
    Buffer.from(workspaceBuild.outputFiles[0].text).toString("base64")
);
root.refs = [
  {
    key: "$recursiveRef",
    literal: "#",
    initial: 0,
    dynamic: "$recursive",
    error: "",
    choices: [[1, 0]],
  },
];
data.routes = [[0, null, "entry", 0, 0]];
const recursive = indexSchema(data);
assert.deepEqual(recursive.siteIds, [0]);
assert.equal(recursive.dynamic(0).key, "$recursiveRef");
assert.equal(recursive.graph.find((c) => c.link).edge, "cycle");
console.log("RECURSIVE_GRAPH_PASSED");
