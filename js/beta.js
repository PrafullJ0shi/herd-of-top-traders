/* Research beta strip (first screen, under the paper tag). Read-only. Fetches four small JSON files the page already uses and says, in plain words,
   how old each one is, which readings are shadows, and when those get their first honest read. Marks any file older than 60 minutes as stale.
   It changes no number, no rule and no call. No colour but the one accent, no motion. See DESIGN.md. */
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const STALE_MIN = 60;
const get = (f) => fetch(`data/${f}.json`, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
const age = (min) => (min < 1 ? "under a minute" : min < 90 ? `${Math.round(min)} min` : min < 2880 ? `${(min / 60).toFixed(1)} h` : `${Math.round(min / 1440)} days`);
const longDate = (iso) => { const d = new Date(`${iso}T00:00:00Z`); return isNaN(d) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }); };

const CSS = `
.rbeta{order:5;margin:18px 0 0;max-width:760px;border-top:1px solid var(--muted-d,#A9A398);padding-top:12px;font:400 13px/1.5 var(--sans,"IBM Plex Sans",sans-serif);color:var(--muted-d,#A9A398)}
.rbeta h2{margin:0 0 6px;font:600 11px/1.4 var(--sans,"IBM Plex Sans",sans-serif);letter-spacing:.1em;text-transform:uppercase;color:var(--text-d,#EFEAE0)}
.rbeta table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;margin:0 0 8px}
.rbeta th,.rbeta td{text-align:left;padding:3px 14px 3px 0;border-bottom:1px solid rgba(169,163,152,.25);font-weight:400;vertical-align:top}
.rbeta th{font-weight:500;color:var(--text-d,#EFEAE0)}
.rbeta td.r{text-align:right;white-space:nowrap}
.rbeta .stale{color:var(--accent-l,#E2486E);font-weight:600}
.rbeta p{margin:0 0 6px}
.rbeta a{color:var(--text-d,#EFEAE0)}`;

async function main() {
  const host = document.querySelector(".papertag"); if (!host) return;
  const [m, lf, vm, un] = await Promise.all([get("meter"), get("live_feed"), get("verified_meter"), get("universe")]);
  if (!m) return;
  const now = Date.now() / 1000;
  const rows = [
    ["Meter v1-30 (the live call)", m.built_at_unix, m.built_at_ist],
    ["Live feed", lf?.updated_unix, lf?.updated_ist],
    ["Verified traders panel", vm?.built_at_unix, vm?.built_at_ist],
    ["Universe counts", un?.updated_unix, un?.updated_ist],
  ].filter((r) => r[1]);
  let anyStale = false;
  const body = rows.map(([name, unix, ist]) => {
    const min = (now - unix) / 60, stale = min > STALE_MIN; anyStale ||= stale;
    return `<tr><td>${esc(name)}</td><td>${esc(String(ist).replace(/ \(UTC\+5:30\)/, ""))}</td><td class="r${stale ? " stale" : ""}">${stale ? "stale, " : ""}${age(min)} ago</td></tr>`;
  }).join("");
  const v3 = m.v3 || {}, sc = v3.scorecard || {};
  const shadow = v3.first_read
    ? `<p>Meter v3 (real human traders only) is a <strong>shadow</strong>: untested, not the call above. Its rules were written down on 2 December 2026 before any v3 score existed. ${sc.logged || 0} paper call${sc.logged === 1 ? "" : "s"} logged so far; the first honest read is on ${esc(longDate(v3.first_read))}, and needs at least ${esc(v3.min_closed_calls)} closed calls. <a href="https://github.com/PrafullJ0shi/herd-of-top-traders/blob/main/${esc(v3.prereg)}">Rules</a>.</p>` : "";
  if (!document.getElementById("rb-css")) { const st = document.createElement("style"); st.id = "rb-css"; st.textContent = CSS; document.head.appendChild(st); }
  const sec = document.createElement("section"); sec.className = "rbeta"; sec.setAttribute("aria-labelledby", "rb-h");
  sec.innerHTML = `<h2 id="rb-h">Research beta</h2>`
    + `<p>No test so far has shown an edge. The live call is meter ${esc(m.live_version || "v1-30")}, and its rules have not changed.${anyStale ? ` <span class="stale">Some data below is more than ${STALE_MIN} minutes old, so treat the call as out of date.</span>` : ""}</p>`
    + `<table><caption class="sr-only" style="position:absolute;left:-9999px">How fresh each data file is</caption><thead><tr><th scope="col">Data</th><th scope="col">Built</th><th scope="col" class="r">Age</th></tr></thead><tbody>${body}</tbody></table>`
    + shadow;
  host.after(sec);
}
main();
