const page = document.documentElement;

// Dark and light switch
const themeButton = document.querySelector("[data-theme-switch]");
function nameTheButton() {
  if (themeButton) themeButton.querySelector("span").textContent = page.dataset.theme === "dark" ? "Light mode" : "Dark mode";
}
nameTheButton();
themeButton?.addEventListener("click", () => {
  page.dataset.theme = page.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("theme", page.dataset.theme); } catch (e) {}
  nameTheButton();
});

// Focus mode hides the menu, so only the case is on the screen
document.querySelectorAll("[data-focus]").forEach((b) => b.addEventListener("click", () => {
  if (page.dataset.focus) delete page.dataset.focus; else page.dataset.focus = "on";
  try { localStorage.setItem("focus", page.dataset.focus || ""); } catch (e) {}
}));

// Sample complaints
document.querySelectorAll("[data-fill]").forEach((button) => button.addEventListener("click", () => {
  const box = document.querySelector("#c");
  box.value = button.dataset.fill;
  box.dispatchEvent(new Event("input"));
  box.focus();
}));

// The AI can take a minute, so show that work has started and stop a second click
document.querySelectorAll("[data-busy]").forEach((form) => form.addEventListener("submit", (event) => {
  const button = event.submitter || form.querySelector("button:not([type=button])");
  if (event.submitter?.name) form.append(Object.assign(document.createElement("input"), { type: "hidden", name: event.submitter.name, value: event.submitter.value }));
  button.dataset.text = button.textContent;
  button.textContent = form.dataset.busy;
  button.disabled = true;
}));
window.addEventListener("pageshow", () => document.querySelectorAll("button[data-text]").forEach((b) => { b.textContent = b.dataset.text; b.disabled = false; }));

// Letter counter with a small ring
document.querySelectorAll("[data-count]").forEach((counter) => {
  const box = document.getElementById(counter.dataset.count);
  const count = () => {
    const used = box.value.length, full = used >= box.maxLength;
    counter.style.setProperty("--used", (100 * used) / box.maxLength);
    counter.classList.toggle("full", full);
    counter.querySelector("b").textContent = full ? "Limit reached: check the end of the text" : `${used} / ${box.maxLength}`;
  };
  box.addEventListener("input", count);
  count();
});

// Filters send themselves
document.querySelectorAll("[data-send]").forEach((list) => list.addEventListener("change", () => list.form.submit()));

// Show or hide the password
document.querySelectorAll("[data-show]").forEach((button) => button.addEventListener("click", () => {
  const box = document.getElementById(button.dataset.show);
  const show = box.type === "password";
  box.type = show ? "text" : "password";
  button.textContent = show ? "Hide" : "Show";
  button.setAttribute("aria-pressed", show);
}));

// Show only the methods that belong to the chosen theft type
document.querySelectorAll("[data-follows]").forEach((list) => {
  const type = document.getElementById(list.dataset.follows);
  const show = () => list.querySelectorAll("optgroup").forEach((group) => {
    group.hidden = group.disabled = group.label !== type.value;
    if (group.disabled && list.selectedOptions[0]?.parentElement === group) list.value = "";
  });
  type.addEventListener("change", show);
  show();
});

// Quick find: Ctrl + K, or the field at the top
const finder = document.getElementById("finder");
if (finder) {
  const box = finder.querySelector("input"), list = finder.querySelector("ul"), say = finder.querySelector("p");
  const pages = [...document.querySelectorAll(".side a[data-name], .side .start")].map((a) => ({ id: a.dataset.name || a.title, text: "Page", to: a.href }));
  let turn = 0;
  const show = (rows, words) => {
    list.replaceChildren(...rows.map((r, i) => { const li = document.createElement("li"), a = document.createElement("a"), id = document.createElement("b"), text = document.createElement("span"); a.href = r.to; id.textContent = r.id; text.textContent = r.text; a.append(id, text); a.classList.toggle("now", !i); li.append(a); return li; }));
    say.textContent = rows.length ? "Use the arrow keys, then Enter." : words;
  };
  const look = async () => {
    const mine = ++turn, words = box.value.trim().toLowerCase(), found = pages.filter((p) => p.id.toLowerCase().includes(words));
    if (!words) return show(pages, "");
    try { const cases = await (await fetch(`/find.json?q=${encodeURIComponent(words)}`)).json(); if (mine === turn) show([...cases, ...found], "Nothing was found."); } catch (e) { if (mine === turn) show(found, "The cases could not be searched. Try again."); }
  };
  const open = () => { finder.showModal(); box.value = ""; look(); };
  document.querySelector("[data-finder]").addEventListener("click", open);
  document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); finder.open ? finder.close() : open(); } });
  box.addEventListener("input", look);
  finder.addEventListener("click", (e) => { if (e.target === finder) finder.close(); });
  box.addEventListener("keydown", (e) => {
    const all = [...list.querySelectorAll("a")], at = all.findIndex((a) => a.classList.contains("now"));
    if (e.key === "Enter" && all[at]) { e.preventDefault(); location.href = all[at].href; }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp" || !all.length) return;
    e.preventDefault(); all[at]?.classList.remove("now"); const next = all[(at + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]; next.classList.add("now"); next.scrollIntoView({ block: "nearest" });
  });
}

// Show only some questions or some history lines
document.querySelectorAll("[data-filter]").forEach((button) => button.addEventListener("click", () => {
  const want = button.dataset.filter;
  button.parentElement.querySelectorAll("[data-filter]").forEach((b) => b.setAttribute("aria-pressed", b === button));
  document.querySelectorAll("[data-state]").forEach((line) => { line.hidden = want !== "all" && line.dataset.state !== want; line.style.display = line.hidden ? "none" : ""; });
  document.querySelectorAll(".q-group").forEach((group) => { const lines = [...group.querySelectorAll("[data-state]")]; group.style.display = lines.length && lines.every((l) => l.hidden) ? "none" : ""; });
  document.querySelectorAll("[data-day]").forEach((day) => { let next = day.nextElementSibling, any = false; while (next && !next.matches("[data-day]")) { any ||= !next.hidden; next = next.nextElementSibling; } day.style.display = any ? "" : "none"; });
}));

// Questions: writing an answer makes it Known, and choosing another state clears the text. Changes are counted before saving
document.querySelectorAll("[data-questions]").forEach((form) => {
  const say = form.querySelector("[data-changed]"), first = say?.textContent, start = new Map([...form.elements].map((f) => [f, f.type === "radio" ? f.checked : f.value]));
  let sent = false;
  form.querySelectorAll('select[name^="s_"]').forEach((state) => {
    const text = form.elements["q_" + state.name.slice(2)];
    text.addEventListener("input", () => { if (text.value.trim()) state.value = "Known"; else if (state.value === "Known") state.value = "Not mentioned"; });
    state.addEventListener("change", () => { if (state.value !== "Known") text.value = ""; else text.focus(); });
  });
  const changed = () => new Set([...start].filter(([f, was]) => f.name && f.type !== "hidden" && (f.type === "radio" ? f.checked !== was : f.value !== was)).map(([f]) => f.name.replace(/^[qs]_/, ""))).size;
  form.addEventListener("input", () => { const n = changed(); if (say) say.textContent = n ? `${n} change${n === 1 ? "" : "s"} not saved yet` : first; });
  form.addEventListener("submit", () => { sent = true; });
  addEventListener("beforeunload", (e) => { if (!sent && changed()) e.preventDefault(); });
});

// Close an open menu with Escape or a click outside
document.addEventListener("click", (e) => document.querySelectorAll(".menu[open]").forEach((m) => { if (!m.contains(e.target)) m.open = false; }));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") document.querySelectorAll(".menu[open]").forEach((m) => { m.open = false; m.querySelector("summary").focus(); }); });

// Small notes beside bars and facts, for the mouse and the keyboard
const tip = Object.assign(document.createElement("div"), { id: "tip", hidden: true });
document.body.append(tip);
window.showTip = (words, x, y) => { tip.hidden = !words; if (!words) return; tip.textContent = words; tip.style.left = Math.max(6, Math.min(x + 12, innerWidth - tip.offsetWidth - 8)) + "px"; tip.style.top = Math.min(y + 16, innerHeight - tip.offsetHeight - 8) + "px"; };
document.addEventListener("pointermove", (e) => { const at = e.target.closest?.("[data-tip]"); if (at) showTip(at.dataset.tip, e.clientX, e.clientY); else if (!e.target.closest?.(".stage canvas, .method-map svg")) tip.hidden = true; });
document.addEventListener("focusin", (e) => { const at = e.target.closest("[data-tip]"), r = at?.getBoundingClientRect(); showTip(at?.matches(":focus-visible") ? at.dataset.tip : "", r?.left || 0, r?.bottom || 0); });

// Technical details: press a mark to read its reason
document.querySelectorAll("[data-say]").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("[data-say].now").forEach((o) => o.classList.remove("now"));
  b.classList.add("now"); document.querySelector("[data-say-here]").textContent = b.dataset.say;
}));
