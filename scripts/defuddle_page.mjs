// Nova's page reader, Defuddle step: a page's HTML on stdin becomes its main content as Markdown on stdout (JSON).
// Usage: node defuddle_page.mjs <folder where npm installed defuddle and linkedom> <page url>
// Defuddle (MIT, Steph Ango) and linkedom (ISC, Andrea Giammarchi) are installed by Nova's Settings, never bundled.
import { createRequire } from "node:module";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [folder, url] = process.argv.slice(2);
const require = createRequire(join(folder, "package.json"));
const { parseHTML } = require("linkedom");
// defuddle/node is published for `import` only, so it is loaded from its file.
const { Defuddle } = await import(pathToFileURL(join(folder, "node_modules", "defuddle", "dist", "node.js")).href);

let html = "";
process.stdin.setEncoding("utf8");
for await (const chunk of process.stdin) html += chunk;

const { document } = parseHTML(html);
const result = await Defuddle(document, url, { markdown: true });
process.stdout.write(JSON.stringify({ title: result.title || "", markdown: result.content || "" }));
