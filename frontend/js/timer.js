// Shared rendering and synchronization for all RCCC timer views.
export const $ = id => document.getElementById(id);
export const format = (n, prefix = "") => {
  n = Math.max(0, Math.floor(n));
  return prefix + Math.floor(n / 3600) + ":" + String(Math.floor(n / 60) % 60).padStart(2, "0") + ":" + String(n % 60).padStart(2, "0");
};
export async function api(path, payload, key) {
  const response = await fetch("/api/" + path, {
    method: payload === undefined ? "GET" : "POST",
    cache: "no-store",
    headers: { ...(payload === undefined ? {} : { "Content-Type": "application/json" }), ...(key ? { "Authorization": "Bearer " + key } : {}) },
    ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
    signal: AbortSignal.timeout(4500)
  });
  const body = await response.json();
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map(e => e.msg).join("; ") : "Request failed");
  }
  return body;
}
export function project(snapshot, advance) {
  const c = snapshot.config;
  let e = Math.max(0, Math.floor((snapshot.precise_elapsed_seconds ?? snapshot.elapsed_seconds) + (snapshot.status === "running" ? advance : 0)));
  const duration = Math.floor(c.countdown_min * 60);
  const max = c.max_min === null ? null : Math.floor(c.max_min * 60);
  const per = Math.floor(c.min_per_end * 60);
  if (max !== null) e = Math.min(e, max);
  const left = duration - e;
  let phase = "normal", message = "", status = snapshot.status;
  if (status === "idle") phase = "idle";
  else if (max !== null && e >= max) { phase = "finished"; status = "finished"; message = c.max_message; }
  else if (left <= 0) { phase = "final_end"; message = c.zero_message; }
  else if (left < Math.floor(c.warning_min * 60)) phase = "warning";
  const clock = phase === "finished" ? "" : phase === "final_end"
    ? (max === null ? format(-left, "+") : format(max - e)) : format(left);
  const step = c.progress_update_percentage;
  const progress = Array.from({ length: c.total_ends }, (_, i) => {
    const raw = Math.min(100, Math.max(0, Math.floor((e - i * per) * 100 / per)));
    return raw === 100 ? 100 : Math.floor(raw / step) * step;
  });
  return {
    ...snapshot, status, phase, clock, message, progress, elapsed_seconds: e, remaining_seconds: left,
    thrown_stones: Math.floor(e * c.num_stones / per) % c.num_stones,
    paced_end: Math.min(c.total_ends, Math.floor(e / per) + 1), show_pacing: ["normal", "warning"].includes(phase)
  };
}
export function sync(render) {
  let snapshot = null, at = 0, lastSuccess = 0, busy = false;
  const emit = () => {
    const stale = !snapshot || performance.now() - lastSuccess > 5000;
    render(snapshot ? project(snapshot, (performance.now() - at) / 1000) : null, stale);
  };
  const accept = (data, latency = 0) => {
    // Discard stale overlapping reads; a mutation response can arrive first.
    if (snapshot && (data.revision < snapshot.revision || (data.revision === snapshot.revision && data.server_time < snapshot.server_time))) return;
    snapshot = data; at = performance.now() - latency / 2; lastSuccess = performance.now(); emit();
  };
  async function refresh() {
    if (busy) return; busy = true;
    const start = performance.now();
    try { accept(await api("state"), performance.now() - start); } catch (_) { emit(); }
    finally { busy = false; }
  }
  refresh();
  setInterval(refresh, 1000);
  setInterval(emit, 250);
  return { refresh, accept, get state() { return snapshot; } };
}
