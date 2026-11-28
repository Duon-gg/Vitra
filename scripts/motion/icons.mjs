import { readFile, writeFile } from "node:fs/promises";
import { fitIcon, resampleIcon, buildPlan, allocOutputs, interpPolar } from "morphicons";

const names = [
  "settings", "gauge", "palette", "cpu", "globe", "book-open", "keyboard",
  "layers", "app-window", "copy", "eye-off", "chart-pie", "check", "power",
  "cloud", "timer", "monitor", "hourglass", "bell", "clipboard", "plug",
  "key-round", "scan-text", "crosshair", "x", "lightbulb", "languages",
  "save", "download", "folder-open", "refresh-cw",
];
const icons = {};
const sampled = {};
function pack(pts, closed) {
  const numbers = Array.from(pts, value => Math.round(value * 100) / 100);
  if (closed) numbers.push(numbers[0], numbers[1]);
  return numbers;
}
for (const name of names) {
  const { default: nodes } = await import("lucide/dist/esm/icons/" + name + ".mjs");
  sampled[name] = resampleIcon(nodes, 48);
  icons[name] = sampled[name].map(({ pts, closed }) => pack(pts, closed));
}
for (const start of ["copy", "save"]) {
  const plan = buildPlan(sampled[start], sampled.check);
  const output = allocOutputs(plan);
  for (let i = 1; i < 8; i++) {
    const t = i / 8;
    interpPolar(plan, t * t * (3 - 2 * t), output);
    icons[start + "-" + i] = output.map((pts, j) => pack(pts, plan.items[j].closed));
  }
}
await writeFile(new URL("../../assets/ui-icons.json", import.meta.url), JSON.stringify(icons));

const webNames = ["settings", "plug", "key-round", "save", "check",
  ...Array.from({ length: 7 }, (_, i) => "save-" + (i + 1))];
const symbols = webNames.map(name => {
  const lines = icons[name].map(points => '<polyline points="' + points.join(" ") + '"/>').join("");
  return '<symbol id="' + name + '" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">' + lines + '</g></symbol>';
});
await writeFile(new URL("../../browser_extension/icons/controls.svg", import.meta.url),
  '<svg xmlns="http://www.w3.org/2000/svg">' + symbols.join("\n") + '</svg>');

// Inline banner paths so the design also opens directly from disk.
const banner = new URL("../../designs/github-banner/index.html", import.meta.url);
let html = await readFile(banner, "utf8");
for (const match of html.matchAll(/<svg([^>]*data-icon="([^"]+)"[^>]*)>[\s\S]*?<\/svg>/g)) {
  const { default: nodes } = await import("lucide/dist/esm/icons/" + match[2] + ".mjs");
  const path = fitIcon(nodes, 24);
  html = html.replace(match[0], '<svg' + match[1] + '><path fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" d="' + path + '"/></svg>');
}
await writeFile(banner, html);
