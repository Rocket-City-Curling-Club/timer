import { $, sync } from "./timer.js";
let layout = "";
sync((s, stale) => {
  $("connection").hidden = !stale;
  $("connection").textContent = s ? "Connection lost • showing estimated time" : "Connecting to timer…";
  if (!s) return;
  document.body.dataset.phase = s.phase;
  $("idle").hidden = s.phase !== "idle";
  $("draw").hidden = s.phase === "idle";
  $("qr-section").hidden = s.local_only;
  $("clock").textContent = s.clock;
  $("clock").hidden = !s.clock;
  $("message").textContent = s.message;
  $("paused").hidden = s.status !== "paused";
  $("pacing").hidden = !s.show_pacing;
  if (!s.show_pacing) return;
  const c = s.config, signature = c.total_ends + "/" + c.num_stones;
  if (layout !== signature) {
    layout = signature;
    $("ends").style.gridTemplateColumns = "repeat(" + c.total_ends + ", minmax(0,1fr))";
    $("ends").replaceChildren(...Array.from({ length: c.total_ends }, (_, i) => {
      const el = document.createElement("div"); el.className = "end"; el.textContent = i + 1; return el;
    }));
    $("rocks").style.gridTemplateColumns = "repeat(" + (c.num_stones / 2) + ", minmax(0,1fr))";
    $("rocks").replaceChildren(...Array.from({ length: c.num_stones }, () => { const img = new Image(); return img; }));
  }
  [...$("ends").children].forEach((el, i) => el.style.setProperty("--fill", s.progress[i] + "%"));
  [...$("rocks").children].forEach((el, i) => {
    const column = i % (c.num_stones / 2), row = Math.floor(i / (c.num_stones / 2));
    const thrown = column * 2 + row < s.thrown_stones;
    const src = thrown ? "/assets/thrown_stone.png" : "/assets/stone.png";
    if (el.getAttribute("src") !== src) el.src = src;
    el.alt = thrown ? "Scheduled stone thrown" : "Stone remaining";
  });
});
