// Draws cases as dots and connections as lines. Every line comes from the server, in the order it was found.
// Used by Patterns, and by the case network when 3D is off. It needs no internet.
(() => {
  const NS = "http://www.w3.org/2000/svg", calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const make = (name, attrs, parent) => { const el = document.createElementNS(NS, name); for (const k in attrs) el.setAttribute(k, attrs[k]); parent?.append(el); return el; };

  // Put connected dots together: one circle of dots for each connected set
  function layout(nodes, edges, width) {
    const near = new Map(nodes.map((n) => [n.id, []]));
    edges.forEach((e) => { near.get(e.from).push(e.to); near.get(e.to).push(e.from); });
    const seen = new Set(), sets = [], at = {};
    nodes.forEach((n) => { if (seen.has(n.id)) return; const set = [], todo = [n.id]; seen.add(n.id);
      while (todo.length) { const id = todo.pop(); set.push(id); near.get(id).forEach((m) => { if (!seen.has(m)) { seen.add(m); todo.push(m); } }); } sets.push(set); });
    let x = 0, y = 0, row = 0;
    sets.forEach((set) => { const r = set.length === 1 ? 0 : Math.max(60, set.length * 17), box = 2 * r + 130, tall = 2 * r + 80;
      if (x && x + box > width) { x = 0; y += row; row = 0; }
      set.forEach((id, i) => { const a = (2 * Math.PI * i) / set.length - Math.PI / 2; at[id] = { x: x + box / 2 + r * Math.cos(a), y: y + tall / 2 + r * Math.sin(a), up: Math.sin(a) < -0.2 }; });
      x += box; row = Math.max(row, tall); if (sets.length === 1) Object.values(at).forEach((p) => { p.x += (width - box) / 2; }); });
    return { at, height: y + row };
  }

  function draw(box) {
    if (box.firstChild) return;
    const { nodes, edges } = box.graphData || JSON.parse(box.dataset.graph), width = Math.max(320, box.clientWidth), { at, height } = layout(nodes, edges, width);
    const bar = document.createElement("div"), say = document.createElement("p"), svg = make("svg", { viewBox: `0 0 ${width} ${height}`, role: "group", "aria-label": `${nodes.length} cases, ${edges.length} connections` });
    bar.className = "graph-bar"; say.className = "say"; say.setAttribute("aria-live", "polite");
    const lines = edges.map((e, i) => { const a = at[e.from], b = at[e.to], g = make("g", { class: "edge " + (e.kind || "exact"), tabindex: 0, role: "button", "aria-label": `${e.from} and ${e.to}: ${e.label}` }, svg);
      make("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "hit" }, g); make("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y }, g);
      const tell = () => show(i); g.addEventListener("click", tell); g.addEventListener("keydown", (k) => { if (k.key === "Enter") tell(); }); return g; });
    nodes.forEach((n) => { const p = at[n.id]; make("circle", { cx: p.x, cy: p.y, r: 9, class: "dot " + (n.kind || "") }, svg); make("text", { x: p.x, y: p.up ? p.y - 17 : p.y + 27, "text-anchor": "middle" }, svg).textContent = n.label; });
    const all = "All possible connections are shown. Press a line to see its reason.";
    let step = edges.length, timer = null;
    function show(i) { lines.forEach((l, j) => l.classList.toggle("now", j === i)); say.textContent = i < 0 ? all : `${edges[i].from} and ${edges[i].to}: ${edges[i].label.replace("suspect_", "")}. Possible connection, not verified.`; }
    function go(n) { step = Math.max(0, Math.min(edges.length, n)); lines.forEach((l, j) => { l.style.display = j < step ? "" : "none"; }); show(step - 1);
      if (!step) say.textContent = "No lines yet. Each step adds the next connection that was found."; if (step === edges.length) stop(); }
    function stop() { clearInterval(timer); timer = null; play.textContent = "Play"; }
    const button = (name, act) => { const b = document.createElement("button"); b.type = "button"; b.className = "small"; b.textContent = name; b.onclick = act; bar.append(b); return b; };
    const play = button("Play", () => { if (timer) return stop(); if (step === edges.length) go(0); play.textContent = "Pause"; timer = setInterval(() => go(step + 1), calm ? 1800 : 1100); });
    button("Back", () => { stop(); go(step - 1); }); button("Next", () => { stop(); go(step + 1); }); button("Show all", () => { stop(); go(edges.length); show(-1); });
    say.textContent = all; box.append(bar, svg, say);
  }
  document.querySelectorAll("[data-graph]").forEach((box) => { const parent = box.closest("details"); if (parent) parent.addEventListener("toggle", () => parent.open && draw(box)); else draw(box); });

  window.drawGraph = draw;
})();
