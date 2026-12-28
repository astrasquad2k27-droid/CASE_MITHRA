// Runs before the page is drawn, so the wrong theme or menu never flashes.
try { document.documentElement.dataset.theme = localStorage.getItem("theme") || "dark"; } catch (e) {}
try { if (localStorage.getItem("menu") === "open") document.documentElement.dataset.menu = "open"; } catch (e) {}
