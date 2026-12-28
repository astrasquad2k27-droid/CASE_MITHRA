// Runs before the page is drawn, so the chosen colours are there from the start
try { document.documentElement.dataset.theme = localStorage.getItem("theme") || "dark"; } catch (e) {}
try { if (localStorage.getItem("focus")) document.documentElement.dataset.focus = "on"; } catch (e) {}
