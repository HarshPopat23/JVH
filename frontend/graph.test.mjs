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
