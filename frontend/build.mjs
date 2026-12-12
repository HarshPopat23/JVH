import { build } from "esbuild";
import { readFile, writeFile } from "node:fs/promises";

const outdir = "../src/jvh/assets";
await build({
  entryPoints: ["app.tsx", "layout.ts", "search.ts"],
  outdir,
  bundle: true,
  minify: true,
  target: "es2020",
  charset: "ascii",
  define: { "process.env.NODE_ENV": '"production"' },
});
// Distribute the dependency notices with each self-contained explorer.
const notices = await Promise.all(
  ["react", "react-dom", "scheduler", "lucide-react"].map(
    async (name) =>
      name +
      "\n" +
      (await readFile("node_modules/" + name + "/LICENSE", "utf8")).trim(),
  ),
);
const path = outdir + "/app.js";
const script = await readFile(path, "utf8");
await writeFile(path, "/*!\n" + notices.join("\n\n") + "\n*/\n" + script);
