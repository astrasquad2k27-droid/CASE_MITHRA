// 3D pictures for Intelligence: the case network and the crime map. They are drawn on a normal canvas, so no graphics card and no internet is needed.
// Every picture has a 2D view and a list with the same information. When a canvas is missing, the 2D view opens by itself.
(() => {
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const mix = (a, b, t) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join()})`;

  // One stage: a camera that turns, zooms and follows a point. draw(view) paints one picture
  function stage(card, start, draw) {
    const canvas = card.querySelector("canvas"), pen = canvas.getContext?.("2d"), flat = card.querySelector(".flat"), flatButton = card.querySelector("[data-flat]");
    const cam = { ...start, x: 0, y: 0, z: 0 }, aim = { ...cam };
    let W = 0, H = 0, fit = 1, drag = null, turning = !calm, visible = true, asked = 0;
    const view = {
      pen, cam, aim, get W() { return W; }, get H() { return H; },
      // A point in space becomes a point on the screen. s is the size at that depth
      at(x, y, z) {
        x -= cam.x; y -= cam.y; z -= cam.z;
        const a = x * Math.cos(cam.yaw) - z * Math.sin(cam.yaw), b = x * Math.sin(cam.yaw) + z * Math.cos(cam.yaw);
        const up = y * Math.cos(cam.pitch) - b * Math.sin(cam.pitch), deep = y * Math.sin(cam.pitch) + b * Math.cos(cam.pitch), s = cam.zoom * fit * start.lens / Math.max(120, start.lens + deep);
        return { x: W / 2 + a * s, y: H * start.middle - up * s, s, deep };
      },
      again() { if (!asked) asked = requestAnimationFrame(paint); }, stop() { turning = false; },
    };
    function paint() {
      asked = 0; if (!pen || canvas.hidden) return;
      let moving = false;
      for (const k of ["yaw", "pitch", "zoom", "x", "y", "z"]) { const gap = aim[k] - cam[k]; if (Math.abs(gap) > (k.length === 1 ? .3 : .001)) { cam[k] += calm ? gap : gap * .14; moving = true; } else cam[k] = aim[k]; }
      if (turning && visible && !document.hidden) { aim.yaw += .0016; cam.yaw += .0016; moving = true; }
      const k = devicePixelRatio || 1; pen.setTransform(k, 0, 0, k, 0, 0); pen.clearRect(0, 0, W, H); draw(view);
      if (moving && visible) view.again();
    }
    const size = () => { const r = canvas.getBoundingClientRect(), k = devicePixelRatio || 1; if (!r.width) return; W = r.width; H = r.height; fit = Math.min(1.25, W / start.wide, H / 560); canvas.width = W * k; canvas.height = H * k; view.again(); };
    const zoom = (f) => { view.stop(); aim.zoom = Math.max(.3, Math.min(6, aim.zoom * f)); view.again(); };
    canvas.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, far: 0 }; view.stop(); canvas.setPointerCapture(e.pointerId); });
    canvas.addEventListener("pointermove", (e) => {
      const r = canvas.getBoundingClientRect();
      if (!drag) { view.over?.(e.clientX - r.left, e.clientY - r.top, e); return; }
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag = { x: e.clientX, y: e.clientY, far: drag.far + Math.abs(dx) + Math.abs(dy) };
      aim.yaw += dx * .007; aim.pitch = Math.max(start.low, Math.min(start.high, aim.pitch + dy * .005)); cam.yaw = aim.yaw; cam.pitch = aim.pitch; view.again();
    });
    canvas.addEventListener("pointerup", (e) => { const r = canvas.getBoundingClientRect(); if (drag && drag.far < 6) view.press?.(e.clientX - r.left, e.clientY - r.top); drag = null; });
    canvas.addEventListener("pointercancel", () => { drag = null; });
    canvas.addEventListener("pointerleave", () => window.showTip(""));
    canvas.addEventListener("wheel", (e) => { if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoom(e.deltaY < 0 ? 1.12 : .89); } }, { passive: false });
    canvas.addEventListener("keydown", (e) => { const turn = { ArrowLeft: [-.15, 0], ArrowRight: [.15, 0], ArrowUp: [0, .1], ArrowDown: [0, -.1] }[e.key]; if (turn) { e.preventDefault(); view.stop(); aim.yaw += turn[0]; aim.pitch = Math.max(start.low, Math.min(start.high, aim.pitch + turn[1])); view.again(); } if (e.key === "+" || e.key === "=") zoom(1.2); if (e.key === "-") zoom(.83); });
    card.querySelectorAll("[data-zoom]").forEach((b) => b.addEventListener("click", () => zoom(+b.dataset.zoom)));
    card.querySelector("[data-reset]").addEventListener("click", () => { Object.assign(aim, start, { x: 0, y: 0, z: 0, yaw: aim.yaw }); view.reset?.(); view.again(); });
    const showFlat = (on) => { canvas.hidden = on; canvas.style.display = on ? "none" : ""; flat.hidden = !on; flatButton.setAttribute("aria-pressed", on); flatButton.textContent = on ? "3D view" : "2D view"; card.querySelectorAll("[data-zoom], [data-reset]").forEach((b) => { b.hidden = on; b.style.display = on ? "none" : ""; }); if (on) view.flat?.(flat); else size(); };
    flatButton.addEventListener("click", () => showFlat(flat.hidden));
    new ResizeObserver(size).observe(canvas); new IntersectionObserver((l) => { visible = l[0].isIntersecting; if (visible) view.again(); }).observe(canvas);
    document.addEventListener("visibilitychange", view.again); new MutationObserver(view.again).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    view.ready = () => { if (!pen) { showFlat(true); flatButton.hidden = true; } else size(); };
    view.isFlat = () => !flat.hidden;
    return view;
  }

  // ---------- Case network ----------
  document.querySelectorAll("[data-network]").forEach((card) => {
    const data = JSON.parse(card.dataset.network), byId = new Map(data.nodes.map((n) => [n.id, n]));
    const list = document.querySelector("[data-look]"), title = document.querySelector("[data-look-title]"), text = document.querySelector("[data-look-text]");
    let kind = "all", nodes = [], edges = [], sets = [], chosen = null, over = null;

    // Connected cases become one cluster. Each cluster is a small ball of dots, and the clusters lie around the centre
    function arrange() {
      edges = data.edges.filter((e) => kind === "all" || e.kind === kind);
      const near = new Map(); edges.forEach((e) => { for (const [a, b] of [[e.from, e.to], [e.to, e.from]]) { if (!near.has(a)) near.set(a, []); near.get(a).push(b); } });
      nodes = [...near.keys()].map((id) => byId.get(id)); const seen = new Set(); sets = [];
      nodes.forEach((n) => { if (seen.has(n.id)) return; const set = [], todo = [n.id]; seen.add(n.id); while (todo.length) { const id = todo.pop(); set.push(byId.get(id)); near.get(id).forEach((m) => { if (!seen.has(m)) { seen.add(m); todo.push(m); } }); } sets.push(set); });
      sets.sort((a, b) => b.length - a.length);
      const golden = Math.PI * (3 - Math.sqrt(5));
      sets.forEach((set, i) => {
        const r = 18 * Math.cbrt(set.length) + 14, far = sets.length === 1 ? 0 : 90 + 44 * Math.sqrt(i), a = i * golden, lift = 1 - 2 * ((i * 0.618) % 1);
        set.centre = [far * Math.cos(a) * 1.25, lift * 95, far * Math.sin(a)]; set.r = r;
        const place = set.map((n, j) => { const y = set.length === 1 ? 0 : 1 - 2 * (j + .5) / set.length, w = Math.sqrt(1 - y * y), t = j * golden; return [w * Math.cos(t) * r, y * r, w * Math.sin(t) * r]; }), at = new Map(set.map((n, j) => [n.id, j])), inside = edges.filter((e) => at.has(e.from));
        for (let turn = 0; turn < 90; turn++) { // dots push each other away, and lines pull them together
          for (let j = 0; j < place.length; j++) for (let k = j + 1; k < place.length; k++) { const d = [0, 1, 2].map((q) => place[j][q] - place[k][q]), q2 = d[0] ** 2 + d[1] ** 2 + d[2] ** 2 + 1, f = 260 / (q2 * Math.sqrt(q2)) * 3; d.forEach((v, q) => { place[j][q] += v * f; place[k][q] -= v * f; }); }
          inside.forEach((e) => { const j = at.get(e.from), k = at.get(e.to), d = [0, 1, 2].map((q) => place[k][q] - place[j][q]), long = Math.hypot(...d) || 1, f = (long - 34) / long * .06; d.forEach((v, q) => { place[j][q] += v * f; place[k][q] -= v * f; }); });
        }
        const mid = [0, 1, 2].map((q) => place.reduce((s, p) => s + p[q], 0) / place.length);
        set.forEach((n, j) => { n.p = place[j].map((v, q) => v - mid[q] + set.centre[q]); n.set = set; });
      });
    }
    const name = (set) => { const some = set.filter((n) => n.kind === "case"), hub = set.find((n) => n.kind === "number"), kinds = [...new Set(some.map((n) => n.type))], ways = [...new Set(some.map((n) => n.how))]; return ways.length === 1 && ways[0] ? ways[0] : kinds.length === 1 ? kinds[0] : hub ? "Shared number, different thefts" : "Several kinds of theft"; };
    const cases = (set) => set.filter((n) => n.kind === "case");

    const view = stage(card, { yaw: .5, pitch: .4, zoom: 1.18, lens: 1300, wide: 900, middle: .53, low: -1.3, high: 1.3 }, (v) => {
      const { pen } = v, ink = css("--strong"), soft = css("--soft"), page = rgb(css("--bg")), one = rgb(css("--c1")), two = rgb(css("--c2")), strong = css("--main");
      nodes.forEach((n) => { n.s = v.at(...n.p); });
      const fade = (deep) => Math.max(.12, Math.min(1, .78 - deep / 620)), dim = (n) => chosen && n.set !== chosen.set;
      [...edges].sort((a, b) => byId.get(b.from).s.deep - byId.get(a.from).s.deep).forEach((e) => {
        const a = byId.get(e.from), b = byId.get(e.to); pen.globalAlpha = fade((a.s.deep + b.s.deep) / 2) * (dim(a) ? .12 : .75); pen.lineWidth = (e.kind === "confirmed" ? 4 : e.kind === "exact" ? 2.2 : 1.3) * Math.min(1.6, a.s.s);
        pen.strokeStyle = e.kind === "confirmed" ? strong : e.kind === "exact" ? `rgb(${two})` : soft; pen.setLineDash(e.kind === "similar" ? [5, 4] : []); pen.beginPath(); pen.moveTo(a.s.x, a.s.y); pen.lineTo(b.s.x, b.s.y); pen.stroke();
      });
      pen.setLineDash([]);
      const words = [];
      [...nodes].sort((a, b) => b.s.deep - a.s.deep).forEach((n) => {
        const base = n.kind === "number" ? two : one, r = (n.kind === "number" ? 7.5 : n.saved ? 9 : 6.5) * n.s.s, light = fade(n.s.deep); pen.globalAlpha = dim(n) ? .16 : 1;
        const paint = pen.createRadialGradient(n.s.x - r * .35, n.s.y - r * .4, r * .1, n.s.x, n.s.y, r * 1.05); paint.addColorStop(0, mix(base, [255, 255, 255], .55 * light)); paint.addColorStop(.5, mix(page, base, .35 + .65 * light)); paint.addColorStop(1, mix(page, base, .2 + .45 * light)); pen.fillStyle = paint;
        pen.beginPath(); if (n.kind === "number") { pen.moveTo(n.s.x, n.s.y - r * 1.25); pen.lineTo(n.s.x + r * 1.25, n.s.y); pen.lineTo(n.s.x, n.s.y + r * 1.25); pen.lineTo(n.s.x - r * 1.25, n.s.y); pen.closePath(); } else pen.arc(n.s.x, n.s.y, r, 0, 7); pen.fill();
        if (n.saved || n === over || n === chosen) { pen.lineWidth = 2; pen.strokeStyle = n === over || n === chosen ? ink : strong; pen.beginPath(); pen.arc(n.s.x, n.s.y, r + 4, 0, 7); pen.stroke(); }
        if (n === over || n === chosen || (chosen ? n.set === chosen.set : n.saved)) words.push([n, r]);
      });
      pen.globalAlpha = 1; pen.font = `500 12px ${css("--mono")}`; pen.textAlign = "center"; const used = [];
      words.reverse().forEach(([n, r]) => { const w = pen.measureText(n.label).width / 2 + 3, y = n.s.y - r - 9; if (n !== over && n !== chosen && used.some((u) => Math.abs(u[0] - n.s.x) < u[2] + w && Math.abs(u[1] - y) < 14)) return; used.push([n.s.x, y, w]); pen.lineWidth = 4; pen.strokeStyle = `rgb(${page})`; pen.lineJoin = "round"; pen.strokeText(n.label, n.s.x, y); pen.fillStyle = ink; pen.fillText(n.label, n.s.x, y); });
    });
    const find = (x, y) => nodes.filter((n) => n.s && Math.hypot(n.s.x - x, n.s.y - y) < 13 * Math.max(.8, n.s.s)).sort((a, b) => a.s.deep - b.s.deep)[0] || null;
    view.over = (x, y, e) => { const n = find(x, y); if (n !== over) { over = n; view.again(); } window.showTip(n ? `${n.label}: ${[n.type, n.area, n.date].filter(Boolean).join(", ")}` : "", e.clientX, e.clientY); e.target.style.cursor = n ? "pointer" : ""; };
    view.press = (x, y) => { const n = find(x, y); if (n) pick(n); else view.reset(); };
    view.reset = () => { chosen = null; Object.assign(view.aim, { x: 0, y: 0, z: 0, zoom: 1.18 }); lines(); view.again(); };
    view.flat = (box) => { box.replaceChildren(); const inner = document.createElement("div"); inner.className = "graph"; inner.graphData = { nodes, edges }; box.append(inner); if (nodes.length) window.drawGraph(inner); else inner.textContent = "No link of this kind yet."; };
    const button = (first, last, act) => { const li = document.createElement("li"), b = document.createElement("button"), a = document.createElement("span"), s = document.createElement("small"); b.type = "button"; a.textContent = first; s.textContent = last; b.append(a, s); b.onclick = act; li.append(b); return li; };
    function pick(n) { chosen = n; view.stop(); const [x, y, z] = n.set.centre; Object.assign(view.aim, { x, y, z, zoom: Math.max(1.6, Math.min(3.4, 130 / n.set.r)) }); lines(); view.again(); }
    function lines() {
      if (!chosen) { title.textContent = "Groups in this network"; text.textContent = sets.length ? `${sets.length} groups of linked cases. Press one to look at it.` : kind === "confirmed" ? "No connection has been confirmed yet. Officers confirm them in Similar Cases." : "No link of this kind yet."; list.replaceChildren(...sets.map((s) => button(name(s), `${cases(s).length} cases`, () => pick(s[0])))); return; }
      const near = edges.filter((e) => e.from === chosen.id || e.to === chosen.id).map((e) => [byId.get(e.from === chosen.id ? e.to : e.from), e]);
      title.textContent = chosen.label; text.textContent = [chosen.type, chosen.area, chosen.date].filter(Boolean).join(", ") + ". Possible links only, not verified unless confirmed.";
      const back = button("All groups", "", view.reset), rows = near.map(([n, e]) => button(n.label, { exact: "Same number", similar: "Similar method", confirmed: "Confirmed" }[e.kind], () => pick(n)));
      if (chosen.to) { const li = document.createElement("li"), a = document.createElement("a"); a.className = "button small"; a.href = chosen.to; a.textContent = `Open ${chosen.label}`; a.style.margin = "12px 0"; li.append(a); rows.unshift(li); }
      list.replaceChildren(...rows, back);
    }
    card.querySelectorAll("[data-show-kind]").forEach((b) => b.addEventListener("click", () => { kind = b.dataset.showKind; card.querySelectorAll("[data-show-kind]").forEach((o) => o.setAttribute("aria-pressed", o === b)); over = null; arrange(); view.reset(); if (view.isFlat()) view.flat(card.querySelector(".flat")); }));
    arrange(); lines(); view.ready();
  });

  // ---------- Crime map ----------
  document.querySelectorAll("[data-map]").forEach((card) => {
    const places = JSON.parse(card.dataset.map), mid = (k) => (Math.min(...places.map((p) => p[k])) + Math.max(...places.map((p) => p[k]))) / 2, lat = mid("lat"), lon = mid("lon"), most = Math.max(1, ...places.map((p) => p.n));
    places.forEach((p) => { p.x = (p.lon - lon) * Math.cos(lat * Math.PI / 180) * 2100; p.z = -(p.lat - lat) * 2100; p.h = p.n / most * 170; }); // 1 degree of longitude is shorter than 1 degree of latitude
    let over = null;
    const view = stage(card, { yaw: -.32, pitch: .6, zoom: 1.05, lens: 3200, wide: 800, middle: .6, low: .15, high: 1.45 }, (v) => {
      const { pen } = v, one = rgb(css("--c1")), page = rgb(css("--bg")), line = css("--line"), ink = css("--strong"), G = 300, step = 50;
      pen.lineWidth = 1; pen.strokeStyle = line;
      for (let g = -G; g <= G; g += step) for (const [a, b] of [[[g, 0, -G], [g, 0, G]], [[-G, 0, g], [G, 0, g]]]) { const p = v.at(...a), q = v.at(...b); pen.beginPath(); pen.moveTo(p.x, p.y); pen.lineTo(q.x, q.y); pen.stroke(); }
      const north = v.at(0, 0, -G - 24); pen.fillStyle = css("--soft"); pen.font = `600 13px ${css("--sans")}`; pen.textAlign = "center"; pen.fillText("North", north.x, north.y);
      const side = 13, labels = [];
      [...places].sort((a, b) => v.at(b.x, 0, b.z).deep - v.at(a.x, 0, a.z).deep).forEach((p) => {
        const foot = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => [p.x + a * side, p.z + b * side]), low = foot.map(([x, z]) => v.at(x, 0, z)), top = foot.map(([x, z]) => v.at(x, p.h + 1.5, z)), glow = p === over ? .28 : 0;
        const face = (points, light) => { pen.fillStyle = light > 0 ? mix(one, [255, 255, 255], Math.min(.7, light + glow)) : mix(page, one, 1 + light + glow > 1 ? 1 : 1 + light + glow); pen.beginPath(); points.forEach((q, i) => i ? pen.lineTo(q.x, q.y) : pen.moveTo(q.x, q.y)); pen.closePath(); pen.fill(); };
        pen.globalAlpha = p.n ? 1 : .45;
        [0, 1, 2, 3].map((i) => [i, (i + 1) % 4]).sort((a, b) => low[b[0]].deep + low[b[1]].deep - low[a[0]].deep - low[a[1]].deep).slice(2).forEach(([i, j]) => face([low[i], low[j], top[j], top[i]], i % 2 ? -.42 : -.16));
        face(top, .3); pen.globalAlpha = 1; const t = v.at(p.x, p.h + 1.5, p.z); p.spot = [t, v.at(p.x, 0, p.z)]; labels.push([p, t]);
      });
      const used = []; pen.font = `500 13px ${css("--sans")}`;
      labels.sort((a, b) => a[1].deep - b[1].deep).forEach(([p, t]) => {
        const words = `${p.name}  ${p.n}`, w = pen.measureText(words).width / 2 + 7; let y = t.y - 20;
        while (used.some((u) => Math.abs(u[0] - t.x) < u[2] + w && Math.abs(u[1] - y) < 23)) y -= 6;
        used.push([t.x, y, w]); if (t.y - y > 26) { pen.strokeStyle = css("--soft"); pen.beginPath(); pen.moveTo(t.x, y + 9); pen.lineTo(t.x, t.y - 2); pen.stroke(); }
        pen.fillStyle = css("--panel"); pen.globalAlpha = .9; pen.beginPath(); pen.roundRect(t.x - w, y - 12, w * 2, 21, 6); pen.fill(); pen.globalAlpha = 1; pen.fillStyle = ink; pen.textAlign = "center"; pen.fillText(words, t.x, y + 3);
      });
    });
    const find = (x, y) => places.find((p) => p.spot && Math.abs(p.spot[0].x - x) < 20 * view.cam.zoom && y > p.spot[0].y - 32 && y < p.spot[1].y + 10) || null;
    view.over = (x, y, e) => { const p = find(x, y); if (p !== over) { over = p; view.again(); } window.showTip(p ? `${p.name}: ${p.n} cases. ${p.top.map((t) => `${t[0]} ${t[1]}`).join(", ")}` : "", e.clientX, e.clientY); e.target.style.cursor = p ? "pointer" : ""; };
    view.press = (x, y) => { const p = find(x, y); if (p) location.href = p.to; };
    view.flat = (box) => {
      const NS = "http://www.w3.org/2000/svg", make = (n, a, to) => { const el = document.createElementNS(NS, n); for (const k in a) el.setAttribute(k, a[k]); to.append(el); return el; }, svg = document.createElementNS(NS, "svg");
      svg.setAttribute("viewBox", "-330 -290 660 560"); svg.style.width = "100%"; box.replaceChildren(svg); const used = [];
      [...places].sort((a, b) => b.n - a.n).forEach((p) => { const a = make("a", { href: p.to }, svg), r = 5 + 22 * Math.sqrt(p.n / most); make("circle", { cx: p.x, cy: p.z, r, fill: css("--c1"), "fill-opacity": .75, stroke: css("--panel"), "stroke-width": 2 }, a); let y = p.z + r + 15; while (used.some((u) => Math.abs(u[0] - p.x) < 112 && Math.abs(u[1] - y) < 16)) y += 5; used.push([p.x, y]); make("text", { x: p.x, y, "text-anchor": "middle", fill: css("--strong"), "font-size": 13 }, a).textContent = `${p.name} ${p.n}`; });
    };
    view.ready();
    document.querySelectorAll("[data-place]").forEach((li) => { li.addEventListener("pointerenter", () => { over = places.find((p) => p.name === li.dataset.place); view.stop(); view.again(); }); li.addEventListener("pointerleave", () => { over = null; view.again(); }); });
  });

  // ---------- Method map (2D). Made from the same distances that make the groups ----------
  document.querySelectorAll("[data-method-map]").forEach((card) => {
    const data = JSON.parse(card.dataset.methodMap), svg = card.querySelector("svg"), all = Object.values(data.places), H = 540, range = (k) => { const v = all.map((p) => p[k]), lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo) * .08 || 1; return [lo - pad, hi + pad]; };
    const full = [...range(0), ...range(1)]; let box = [...full], loners = true, drag = null;
    const draw = () => {
      const W = svg.clientWidth || 800, sx = (v) => (v - box[0]) / (box[1] - box[0]) * W, sy = (v) => H - (v - box[2]) / (box[3] - box[2]) * H, out = [];
      const groups = Object.entries(data.groups).filter(([n]) => n !== "-1").map(([n, ids]) => { const at = ids.map((i) => data.places[i]), m = (k) => at.reduce((s, p) => s + p[k], 0) / at.length; return { n: +n + 1, ids, x: sx(m(0)), y: sy(m(1)), r: 8 * Math.sqrt(ids.length) + 9 }; });
      if (loners) (data.groups["-1"] || []).forEach((i) => out.push(`<circle cx="${sx(data.places[i][0])}" cy="${sy(data.places[i][1])}" r="3.5" fill="var(--soft)" fill-opacity=".6" data-tip="${i}: not in a group"/>`));
      groups.forEach((g) => { out.push(`<circle class="g" cx="${g.x}" cy="${g.y}" r="${g.r}" data-tip="Group ${g.n}: ${g.ids.length} cases"/>`); g.ids.forEach((i, k) => { const d = 8 * Math.sqrt(k + .3), a = k * 2.39996; out.push(`<circle cx="${g.x + d * Math.cos(a)}" cy="${g.y + d * Math.sin(a)}" r="4.5" fill="var(--c1)" data-tip="${i}, group ${g.n}"/>`); }); out.push(`<text x="${g.x}" y="${g.y - g.r - 5}" text-anchor="middle" font-weight="600">${g.n}</text>`); });
      svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.innerHTML = out.join("");
    };
    const zoom = (f) => { const [a, b, c, d] = box, x = (a + b) / 2, y = (c + d) / 2; box = [x - (x - a) * f, x + (b - x) * f, y - (y - c) * f, y + (d - y) * f]; draw(); };
    svg.addEventListener("pointerdown", (e) => { drag = [e.clientX, e.clientY]; svg.setPointerCapture(e.pointerId); }); svg.addEventListener("pointerup", () => { drag = null; });
    svg.addEventListener("pointermove", (e) => { if (!drag) return; const u = (box[1] - box[0]) / svg.clientWidth * (e.clientX - drag[0]), w = (box[3] - box[2]) / H * (e.clientY - drag[1]); box = [box[0] - u, box[1] - u, box[2] + w, box[3] + w]; drag = [e.clientX, e.clientY]; draw(); });
    card.querySelector("[data-loners]").addEventListener("click", (e) => { loners = !loners; e.target.setAttribute("aria-pressed", loners); draw(); });
    card.querySelector("[data-fit]").addEventListener("click", () => { box = [...full]; draw(); }); card.querySelector("[data-in]").addEventListener("click", () => zoom(.75)); card.querySelector("[data-out]").addEventListener("click", () => zoom(1.33));
    addEventListener("resize", draw); draw();
  });
})();
