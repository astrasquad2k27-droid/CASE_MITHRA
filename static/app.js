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

// The side menu opens when the mouse is over it. This button keeps it open.
const menuButton = document.querySelector("[data-menu-switch]");
function nameTheMenu() {
  const open = page.dataset.menu === "open";
  menuButton?.setAttribute("aria-pressed", open);
}
nameTheMenu();
menuButton?.addEventListener("click", () => {
  if (page.dataset.menu === "open") delete page.dataset.menu; else page.dataset.menu = "open";
  try { localStorage.setItem("menu", page.dataset.menu || ""); } catch (e) {}
  nameTheMenu();
});

// Sample complaints
document.querySelectorAll("[data-fill]").forEach((button) => button.addEventListener("click", () => {
  const box = document.querySelector("#c");
  box.value = button.dataset.fill;
  box.dispatchEvent(new Event("input"));
  box.focus();
}));

// The AI can take a minute, so show that work has started and stop a second click
document.querySelectorAll("[data-busy]").forEach((form) => form.addEventListener("submit", () => {
  const button = form.querySelector("button:not([type=button])");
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
