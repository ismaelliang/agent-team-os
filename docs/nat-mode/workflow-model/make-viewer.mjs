// 用法: node make-viewer.mjs <含 chart.mmd 的输出目录>
import fs from "node:fs";
import path from "node:path";

const dir = process.argv[2];
const tools = path.join(process.env.HOME, ".cache/statechart-tools");
const pele = path.join(tools, "pele/node_modules/pele/dist/pele.global.js");
const ref = path.join(
  process.env.HOME,
  ".claude/plugins/cache/cursor-plugins/pstack/0.15.51/skills/statechart/references/render.md",
);
const css = fs.readFileSync(ref, "utf8").match(/```css\n([\s\S]*?)```/)[1];
const mmd = fs.readFileSync(path.join(dir, "chart.mmd"), "utf8");
fs.copyFileSync(pele, path.join(dir, "pele.global.js"));
const html = `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>pstack statechart</title>
<style>
  html, body { margin: 0; height: 100%; background: #fff; }
  #diagram { width: 100vw; height: 100vh; }
${css}
</style>
</head>
<body>
<div id="diagram" class="pele"></div>
<script src="pele.global.js"></script>
<script>
  const source = ${JSON.stringify(mmd)};
  pele.mount(document.getElementById("diagram"), source, {
    limit: 1000000,
    outputLimit: 8000000,
    maxEdges: 10000,
    zoom: { always: true, controls: true },
    onError: (e) => { document.getElementById("diagram").textContent = String(e); },
  });
</script>
</body>
</html>
`;
fs.writeFileSync(path.join(dir, "viewer.html"), html);
console.log("wrote", path.join(dir, "viewer.html"));
