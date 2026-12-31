import { $, api, sync, format } from "./timer.js";
const numeric = ["countdown_min", "max_min", "warning_min", "min_per_end", "total_ends", "num_stones", "elapsed_min"];
const fields = [...numeric, "zero_message", "max_message"];
const defaults = { countdown_min: 105, max_min: null, warning_min: 15, min_per_end: 15, total_ends: 8, num_stones: 16, elapsed_min: 0, zero_message: "FINISH THIS END", max_message: "TIME'S UP" };
let presets = [], key = "", authorized = false, stale = true, current = null, pending = false;
function feedback(text) { $("feedback").textContent = text }
function preview() {
  const max = $("max_min").value;
  $("summary").textContent = $("countdown_min").value + " min countdown · " + $("total_ends").value + " ends\n" + (max ? max + " min maximum" : "Unlimited overtime") + " · " + $("warning_min").value + " min warning";
}
function populate() {
  const data = presets.find(p => p.id === $("preset").value)?.config ?? defaults;
  fields.forEach(n => { $(n).value = data[n] ?? "" }); preview();
}
async function loadPresets() {
  try {
    presets = await api("presets");
    $("preset").replaceChildren(...[...presets, { id: "", name: "Custom timer" }].map(p => new Option(p.name, p.id)));
    const league = presets.find(p => p.id === "league_config");
    $("preset").value = league?.id ?? presets[0]?.id ?? "";
    populate();
  } catch (e) { feedback("Cannot load presets: " + e.message); $("preset").replaceChildren(new Option("Custom timer", "")); populate(); }
}
function updateButtons() {
  const active = current && ["running", "paused"].includes(current.status);
  $("active-controls").hidden = !(active || current?.status === "finished");
  $("pause").hidden = current?.status !== "running";
  $("resume").hidden = current?.status !== "paused";
  $("minus").disabled = $("plus").disabled = stale || pending || !active;
  $("pause").disabled = $("resume").disabled = $("stop").disabled = stale || pending;
  $("start").disabled = stale || pending || active || !authorized;
  $("start").textContent = active ? "Draw already active" : "Start draw";
}
const controller = sync((s, offline) => {
  stale = offline;
  $("network").textContent = offline ? "Offline" : "Connected";
  $("network").classList.toggle("offline", offline);
  if (!s) { updateButtons(); return; }
  current = s;
  const live = document.querySelector(".live"); live.dataset.phase = s.phase;
  $("phase").textContent = s.status === "idle" ? "Ready" : s.status === "paused" ? "Paused" : s.phase === "finished" ? "Draw complete" : s.phase === "final_end" ? "Final end" : s.phase === "warning" ? "Warning" : "Draw in progress";
  $("running-preset").textContent = s.status === "idle" ? "" : s.preset ?? "";
  $("clock").textContent = s.status === "idle" ? "Ready" : s.clock;
  $("message").textContent = s.message;
  $("elapsed").textContent = "Elapsed: " + format(s.elapsed_seconds);
  updateButtons();
});
function lock() { key = ""; authorized = false; $("login").hidden = false; $("controls").hidden = true; $("key").value = ""; updateButtons() }
$("login-form").addEventListener("submit", async e => {
  e.preventDefault(); const candidate = $("key").value;
  try { await api("auth", {}, candidate); key = candidate; authorized = true; $("login").hidden = true; $("controls").hidden = false; $("key").value = ""; feedback(""); updateButtons(); }
  catch (err) { feedback(err.message) }
});
$("logout").addEventListener("click", lock);
$("preset").addEventListener("change", populate);
fields.forEach(n => $(n).addEventListener("input", preview));
async function command(path, payload) {
  if (!authorized || stale || pending || !controller.state) return;
  pending = true; updateButtons(); feedback("");
  try {
    const result = await api(path, { ...payload, revision: controller.state.revision }, key);
    controller.accept(result);
    feedback(path === "start" ? "Draw started." : "Timer updated.");
  } catch (err) { feedback(err.message); await controller.refresh(); if (err.message.includes("Invalid volunteer")) lock(); }
  finally { pending = false; updateButtons() }
}
$("start-form").addEventListener("submit", e => {
  e.preventDefault();
  const overrides = {};
  fields.forEach(n => overrides[n] = numeric.includes(n) ? ($(n).value === "" ? null : Number($(n).value)) : $(n).value);
  if (!confirm("Start " + ($("preset").selectedOptions[0]?.text ?? "draw") + "?")) return;
  command("start", { preset: $("preset").value || null, overrides });
});
$("pause").onclick = () => command("action", { action: "pause" });
$("resume").onclick = () => command("action", { action: "resume" });
$("minus").onclick = () => command("action", { action: "adjust", seconds: -60 });
$("plus").onclick = () => command("action", { action: "adjust", seconds: 60 });
$("stop").onclick = () => { if (confirm("End this draw and return the rink display to idle?")) command("action", { action: "stop" }) };
async function initialize() {
  $("login").hidden = true;
  $("controls").hidden = true;

  try {
    const mode = await api("control-mode");

    if (mode.require_passcode) {
      $("login").hidden = false;
    } else {
      authorized = true;

      $("controls").hidden = false;
      $("logout").hidden = true;
    }
  } catch (err) {
    feedback(err.message);
  }

  await loadPresets();
  updateButtons();
}

initialize();
