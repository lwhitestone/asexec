"use strict";
const $ = (id) => document.getElementById(id);
const main = $("main"),
  drawer = $("drawer");
const escape = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const date = (t) =>
  t
    ? new Date(t).toLocaleString("en-GB", {
        timeZone: "UTC",
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
const phases = {
  before: "Before run",
  post: "After run",
  approval: "Before run · signatures only",
};
const due = (row) => (row.phase === "post" ? "post" : "before");
const phaseHelp = {
  approval: "Promise signatures alone complete this row before the run.",
  before: "Record the outcome and get the evidence signed before the run.",
  post: "Sign the promise before the run. Record the outcome and get the evidence signed after the run.",
};
const count = (rows, predicate) => rows.filter(predicate).length;
const approved = signatureComplete;
const allSigners = (r) => r.rows.flatMap((row) => row.signers);
const signed = (r) => count(allSigners(r), (s) => s.status === "approved");
const done = (row) =>
  approved(row) &&
  (row.phase === "approval" ||
    (row.outcome === "fulfilled" &&
      row.signers.every((s) => s.result === "fulfilled") &&
      (!row.need || ["Signed result", "Signed evidence"].includes(row.need) || row.note.trim())));
const state = (kind, label) =>
  '<span class="state ' +
  kind +
  '"><i>' +
  { good: "✓", wait: "·", neutral: "–", bad: "!", before: "i" }[kind] +
  "</i>" +
  escape(label) +
  "</span>";
const pill = (kind, label) => '<span class="pill ' + kind + '">' + escape(label) + "</span>";
const flag = (value, waiting = false) =>
  value
    ? pill("good completion", "✓ Yes")
    : pill(waiting ? "neutral completion" : "wait completion", waiting ? "Later" : "No");
const sub = (text) => '<div class="sub clip">' + escape(text) + "</div>";
const closeBtn =
  '<button id="close" aria-label="Close" aria-keyshortcuts="Escape"><kbd>Esc</kbd> ×</button>';
const search = '<input type="search" id="search" aria-label="Search" placeholder="Search">';
const stages = {
  review: "Work needed before run",
  pre: "Ready to run",
  open: "Work needed after run",
  closed: "Fully complete",
};
const stage = (r) =>
  r.stopped ? "review" : r.post ? "closed" : r.finished ? "open" : r.pre ? "pre" : "review";
const status = (r) =>
  r.sourceChanged ? "Source changed" : r.stopped ? "Stopped" : stages[stage(r)];
let selection = 0;
let runs = [],
  active,
  filter = "all",
  token = "",
  busy = false,
  timer;
if (!preview && !hosted) {
  token = location.hash.slice(1) || sessionStorage.getItem("asexec");
  history.replaceState(null, "", location.pathname + location.search);
  if (token) sessionStorage.setItem("asexec", token);
}
$("mode").textContent = hosted
  ? "Private preview"
  : preview
    ? "Offline preview"
    : managed
      ? ""
      : "Local workspace";
function syncState(ok) {
  const el = $("refresh");
  el.textContent = managed ? (ok ? "Auto-sync on" : "Retry sync") : "Refresh";
  el.title = managed
    ? ok
      ? "Checks for new signatures, evidence and edits every 3 seconds and when you reload. Pauses while you edit."
      : "Retry the connection to the agent and load the latest saved changes."
    : "Reload saved records";
  el.classList.toggle("synced", ok && managed);
  el.setAttribute("aria-disabled", String(ok && managed));
}
syncState(true);
function toast(msg) {
  $("toast").textContent = msg;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 4500);
}
async function api(edit, route = "/runs") {
  const network = document.createElement("div");
  const timer = setTimeout(() => {
    if (
      route === "/status" ||
      route.startsWith("/job") ||
      edit?.kind === "activity" ||
      document.querySelector(".agent-progress")
    )
      return;
    network.className = "network-progress";
    network.setAttribute("role", "status");
    network.textContent = edit ? "Saving changes…" : "Loading updates…";
    (drawer.open ? drawer : document.body).append(network);
  }, 350);
  try {
    const response = await fetch(route, {
      method: edit ? "POST" : "GET",
      headers: {
        ...(!hosted ? { Authorization: "Bearer " + token } : {}),
        "Content-Type": "application/json",
        "X-AsExec": "dashboard",
      },
      keepalive: edit?.kind === "activity",
      body: edit ? JSON.stringify(edit) : undefined,
    });
    if (teamGateway && response.status === 401) {
      location.replace("/");
      throw Error("Sign in again.");
    }
    const data = await response.json();
    if (!response.ok) throw Error(data.error || "Open the private link printed by the dashboard.");
    return data;
  } finally {
    clearTimeout(timer);
    network.remove();
  }
}
const showingPeople = () => new URLSearchParams(location.search).get("view") === "people";
function switchPage(people) {
  if (busy) return;
  active = null;
  if (people !== showingPeople()) {
    history.pushState(null, "", location.pathname + (people ? "?view=people" : ""));
  }
  refresh();
}
$("people").onclick = () => switchPage(true);
window.onpopstate = () => {
  drawer.close();
  active = null;
  refresh();
};
async function refresh() {
  busy = true;
  for (const id of ["who", "activity", "home", "people", "refresh"]) $(id).disabled = true;
  main.innerHTML = '<div class="empty">Reading saved registers…</div>';
  try {
    const people = showingPeople();
    if (managed) {
      await loadBoard();
      const offline = (await api(null, "/status")).offline;
      syncState(!offline);
      $("mode").textContent = offline
        ? "Agent offline · saved view"
        : hosted
          ? ""
          : managed
            ? ""
            : "Local workspace";
    }
    $("people").classList.toggle("current", people);
    $("home").classList.toggle("current", !people);
    document.title = people ? "AsExec · People & keys" : "AsExec · Experiments";
    if (people) {
      $("crumb").textContent = "";
      const saved = managed ? directoryUsers : preview ? [] : await api(null, "/people");
      if (showingPeople()) showPeople(saved);
      return;
    }
    if (!managed)
      runs = preview
        ? JSON.parse(localStorage.getItem("asexec-v2") || "null") || structuredClone(preview)
        : await api();
    if (!preview && !managed) directoryUsers = await api(null, "/people").catch(() => []);
    if (!showingPeople()) openRun(active?.id || wantedRun());
  } catch (e) {
    syncState(false);
    runs = [];
    active = null;
    main.innerHTML = '<div class="empty">' + escape(displayText(e.message)) + "</div>";
  } finally {
    busy = false;
    for (const id of ["who", "activity", "home", "people", "refresh"]) $(id).disabled = false;
    showOperator();
    if (managed && !operator && !drawer.open) chooseOperator();
  }
}
function openRun(id) {
  const draft = imports.find((x) => x.id === id);
  active = runs.find((r) => r.id === (draft?.run || id));
  const waiting = !active && draft && !draft.run;
  if (managed)
    history.replaceState(
      null,
      "",
      location.pathname +
        (active || waiting ? "?run=" + encodeURIComponent(active?.id || id) : ""),
    );
  filter = "all";
  selection = 0;
  $("crumb").textContent = active?.title || (waiting ? draft.title : "");
  $("crumb").className = "clip";
  main.className = active || waiting ? "" : "list";
  if (active) detail();
  else if (waiting) importPage(draft);
  else portfolio();
  window.scrollTo(0, 0);
}
$("brand").onclick = () => $("home").click();
$("home").onclick = () => {
  if (showingPeople()) switchPage(false);
  else if (!busy) openRun();
};
$("refresh").onclick = () => {
  if (!managed || !$("refresh").classList.contains("synced")) refresh();
};
function bindTable(render, pick) {
  function update() {
    const items = render($("search").value.trim().toLowerCase());
    $("body").innerHTML =
      items.join("") || '<tr><td class="empty" colspan="9">No matching entries</td></tr>';
    wireEvidence();
    markSelection(0);
    $("body")
      .querySelectorAll("tr[data-id]")
      .forEach((tr) => {
        tr.onfocus = () => markSelection(tr.sectionRowIndex);
        tr.onclick = () => {
          markSelection(tr.sectionRowIndex);
          pick(tr.dataset.id);
        };
        tr.onkeydown = (e) => {
          if (e.target === tr && ["Enter", " "].includes(e.key)) {
            e.preventDefault();
            tr.click();
          }
        };
      });
  }
  choices(
    "search",
    showingPeople()
      ? [...directoryUsers, ...demoPeople].flatMap((p) => [p.name, p.title])
      : active
        ? active.rows.flatMap((p) => [p.id, ...p.signers.map((s) => s.name), ...(p.clauses || [])])
        : runs.map((r) => r.title),
  );
  $("search").oninput = update;
  update();
  return update;
}
const runColumns = {
  title: "Experiment",
  stage: "Stage",
  pre: "Ready to run",
  post: "Fully complete",
  signed: "Promises signed",
  read: "Register read · UTC",
};
const titleOrder = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
const runSort = { key: "read", descending: true };

function sortHeaders(columns, sort) {
  return Object.entries(columns)
    .map(([key, label]) => {
      const direction = sort.descending ? "descending" : "ascending";
      const description = key === "signed" ? "percentage of promises signed" : label;
      return `<th scope="col"${key === sort.key ? ' aria-sort="' + direction + '"' : ""}>
      <button data-sort="${key}" title="Sort by ${description}">${label}<span aria-hidden="true"></span></button></th>`;
    })
    .join("");
}

function bindSort(sort, update, descendingFirst = []) {
  for (const button of main.querySelectorAll("[data-sort]")) {
    button.onclick = () => {
      const key = button.dataset.sort;
      sort.descending = key === sort.key ? !sort.descending : descendingFirst.includes(key);
      sort.key = key;
      main.querySelector("[aria-sort]")?.removeAttribute("aria-sort");
      button.parentElement.setAttribute("aria-sort", sort.descending ? "descending" : "ascending");
      update();
    };
  }
}

function compareRuns(a, b) {
  const { key: sortBy, descending } = runSort;
  const newestFirst = b.read - a.read;
  if (sortBy === "read" && (!Number.isFinite(a.read) || !Number.isFinite(b.read))) {
    return Number(Number.isFinite(b.read)) - Number(Number.isFinite(a.read));
  }
  const order = sortBy === "title" ? titleOrder.compare(a.title, b.title) : a[sortBy] - b[sortBy];
  return (descending ? -order : order) || newestFirst || titleOrder.compare(a.title, b.title);
}

function portfolio() {
  const kept = runs.filter((r) => !r.archived);
  const entries = runs.map((run) => {
    const n = count(run.rows, approved);
    return {
      run,
      n,
      title: run.title,
      stage: Object.keys(stages).indexOf(stage(run)),
      pre: Number(run.pre),
      post: Number(run.post),
      signed: n / (run.rows.length || 1),
      read: Date.parse(run.read),
    };
  });
  const items = Object.entries(stages).map(([key, label], i) => [
    label,
    count(kept, (r) => stage(r) === key) + (key === "review" ? pendingImports().length : 0),
    ["var(--todo)", "#087450", "var(--todo)", "#087450"][i],
  ]);
  main.innerHTML = `
        <h1>Experiments (${kept.length + pendingImports().length})</h1><p class="sub">${managed ? "Open an experiment and click the blue button. For a new experiment, choose Add plan." : "Each experiment counts once, under its current stage."} All times UTC.</p>
        <div class="stats">${items.map(([name, n, color]) => `<div class="stat"><div class="flex"><span class="dot" style="background:${color}"></span>${name}</div><strong>${n}</strong></div>`).join("")}</div>
        <div class="box"><div class="tools"><h2>All runs</h2><div class="actions">${search}
        <select id="scope" aria-label="Filter runs"><option value="all">All stages</option>${Object.entries(
          stages,
        )
          .map(([k, v]) => `<option value="${k}">${v}</option>`)
          .join("")}${kept.length < runs.length ? `<option value="deleted">Deleted (${runs.length - kept.length})</option>` : ""}</select>${managed ? button("newDoc", "Add plan", "primary") : ""}</div></div>
        <div style="overflow:auto"><table class="portfolio"><colgroup>
        <col><col style="width:209px"><col style="width:128px"><col style="width:132px"><col style="width:140px"><col style="width:160px"><col style="width:36px">
        </colgroup><thead><tr>${sortHeaders(runColumns, runSort)}<th></th></tr></thead><tbody id="body"></tbody></table></div></div>
        <div class="caption">Before the run, sign every promise and verify the required evidence. After the run, record the finish time and verify the remaining evidence.</div>`;
  if ($("newDoc")) $("newDoc").onclick = addDocument;
  const drafting = (q) =>
    !["all", "review"].includes($("scope").value)
      ? []
      : pendingImports()
          .filter((x) => x.title.toLowerCase().includes(q))
          .map(
            (x) =>
              `<tr tabindex="0" data-id="${escape(x.id)}" class="import-row"><td><div class="flex"><div class="portrait">${x.error ? "!" : "<i></i>"}</div>
        <div class="clip"><div class="name">${escape(x.title)}</div>${sub(x.error ? "Click to see why or try again" : "The promises appear here when they are ready")}</div></div></td>
        <td>${pill(x.error ? "bad" : "wait", x.error ? "Import failed" : stages.review)}</td><td colspan="4">${x.error ? "" : `Importing promises… <small data-import="${escape(x.id)}" aria-hidden="true">${importTime(x)}</small>`}</td><td class="arrow">›</td></tr>`,
          );
  const update = bindTable(
    (q) => [
      ...drafting(q),
      ...entries
        .filter(({ run: r }) => {
          const scope = $("scope").value;
          return (
            (r.title + " " + r.id + " " + status(r)).toLowerCase().includes(q) &&
            !!r.archived === (scope === "deleted") &&
            (["all", "deleted"].includes(scope) || stage(r) === scope)
          );
        })
        .sort(compareRuns)
        .map(({ run: r, n }) => {
          const initials = r.title
            .split(/\s+/)
            .slice(0, 2)
            .map((x) => x[0])
            .join("");
          return `<tr tabindex="0" data-id="${escape(r.id)}"><td><div class="flex"><div class="portrait">${escape(initials)}</div>
        <div class="clip"><div class="name">${escape(r.title)}</div>${sub("Register v" + r.version + " · " + r.rows.length + (r.rows.length === 1 ? " promise" : " promises") + (r.imported ? " · Imported" : managed && !r.managed ? " · Archive" : r.simulationComplete ? " · Simulation verified" : r.managed ? " · " + r.notice : r.demo ? " · Simulation" : " · " + (r.practice ? "Practice · " : "") + r.id.slice(0, 8)))}</div></div></td>
        <td>${pill(["pre", "closed"].includes(stage(r)) ? "good" : "wait", status(r))}</td>
        <td>${flag(r.pre)}${r.readyCheck && r.pre ? sub(date(r.readyCheck)) : ""}</td><td>${flag(r.post, !r.finished)}</td>
        <td>${n} / ${r.rows.length}<div class="bar"><div style="width:${(100 * n) / (r.rows.length || 1)}%"></div></div></td>
        <td>${date(r.read)}${r.finished ? sub("End " + date(r.finished)) : ""}</td><td class="arrow">›</td></tr>`;
        }),
    ],
    openRun,
  );
  $("scope").onchange = () => {
    noteInteraction("Filter experiments · " + $("scope").selectedOptions[0].text);
    update();
  };
  bindSort(runSort, update, ["pre", "post", "signed", "read"]);
}
function outcome(row) {
  if (row.deletion) return state("wait", "Deletion pending");
  if (row.signers.some((s) => s.status === "rejected" || (s.resultAt && !s.result)))
    return state("bad", "Declined");
  if (row.request) return state("wait", "Requested");
  if (row.edited) return state("wait", "Needs review");
  if (row.phase === "approval")
    return approved(row) ? state("good", "Approved") : state("wait", "Signatures only");
  if (row.outcome === "simulated") return state("before", "Simulated");
  if (row.record && !done(row) && row.outcome === "fulfilled")
    return state("wait", "Needs signature");
  if (done(row))
    return row.record?.simulated ? state("before", "Simulated") : state("good", "Passed");
  if (!row.outcome) return state(row.phase === "post" ? "neutral" : "wait", "Pending");
  return state("bad", row.outcome === "fulfilled" ? "Check signatures" : row.outcome);
}
// The header supplies a shared UTC date. A different day is always printed inline.
const utcDay = (t) => new Date(t).toISOString().slice(0, 10);
const shortDay = (t) =>
  new Date(t).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
function signatureDay(rows) {
  const counts = new Map();
  for (const r of rows)
    for (const s of r.signers)
      for (const t of [s.at, s.resultAt]) {
        if (!t || !Number.isFinite(Date.parse(t))) continue;
        const day = utcDay(t);
        counts.set(day, (counts.get(day) || 0) + 1);
      }
  return [...counts.keys()].sort((a, b) => counts.get(b) - counts.get(a))[0];
}
function signerDecision(row, s, result) {
  const value = result ? s.resultAt : s.at;
  const time = value && Number.isFinite(Date.parse(value)) ? value : null;
  const declined = result ? !s.result && !!time : s.status === "rejected";
  const signed = result ? !!s.result : s.status === "approved";
  const simulated = result && (row.outcome === "simulated" || row.record?.simulated);
  const label = declined
    ? "Declined"
    : signed
      ? simulated
        ? "Simulated"
        : "Signed"
      : !result && s.status === "stale"
        ? "Re-sign"
        : !result && s.status === "unknown"
          ? "Unverified"
          : "Pending";
  return { time, signed, declined, label, simulated };
}
function signedBy(s, result) {
  const receipt = s[result ? "evidenceReceipt" : "promiseReceipt"];
  if (!receipt?.administrator || !(result ? s.result : s.status === "approved")) return "";
  return receipt.administrator + " (Administrator) for " + s.name;
}
function rowSignatures(row, result, day) {
  if (result && row.phase === "approval") return '<span class="muted">N/A</span>';
  if (!row.signers.length) return '<span class="muted">Unassigned</span>';
  if (
    (active.demo || active.managed) &&
    row.signers.every((s) => signerDecision(row, s, result).label === "Pending")
  ) {
    const names = row.signers.map((s) => s.name).join(", ");
    const requested = result ? row.evidenceRequest || row.fulfillmentRequest : row.promiseRequest;
    const label = requested ? "Pending" : "Not requested";
    return (
      '<div class="signatures"><span class="signature-name">' +
      escape(names) +
      '</span><span class="muted">' +
      label +
      "</span></div>"
    );
  }
  return (
    '<div class="signatures">' +
    row.signers
      .map((s) => {
        const { time, signed, declined, label, simulated } = signerDecision(row, s, result);
        const clock =
          time && (signed || declined)
            ? (utcDay(time) === day ? "" : shortDay(time) + " ") +
              new Date(time).toISOString().slice(11, 19)
            : "";
        const name = signedBy(s, result) || s.name;
        const details = [
          name,
          result ? "Evidence" : "Promise",
          label,
          clock ? stamp(time) : signed ? "Time unavailable" : "",
        ]
          .filter(Boolean)
          .join(" · ");
        const kind = declined ? "bad" : !signed ? "wait" : simulated ? "before" : "good";
        return `<span class="receipt ${kind}" title="${escape(details)}" aria-label="${escape(details)}">
      <span class="signature-name">${escape(name)}</span>
      ${signed ? "" : "<span>" + label + "</span>"}
      ${clock ? '<time datetime="' + escape(time) + '">' + escape(clock) + "</time>" : signed ? "<span>Time unavailable</span>" : ""}
    </span>`;
      })
      .join("") +
    "</div>"
  );
}
function needsMySignature(row) {
  return Boolean(
    active.managed &&
    !active.imported &&
    row.signers.some(
      (s) =>
        s.name === operator &&
        (s.packets?.delete || s.packets?.promise || (active.promisesSigned && s.packets?.evidence)),
    ),
  );
}
function registerRow(row, day) {
  const mine = needsMySignature(row);
  return `<tr tabindex="0" data-id="${escape(row.id)}" class="${mine ? "assigned" : ""}">
        <td class="id">${escape(row.id)}</td>
        <td class="promise-text" title="${escape(describe(row.text))}">${row.edited ? '<span class="tag wait">Edited</span> ' : ""}${escape(row.summary || row.text)}</td>
        <td title="${phaseHelp[row.phase]}"><span class="tag ${due(row)}">${phases[due(row)]}</span></td>
        <td>${isMine(row) ? '<span class="your-turn">Yours</span>' : ""}${rowSignatures(row, false, day)}</td>
        <td>${outcome(row)}</td>
        <td>${
          row.phase === "approval"
            ? '<span class="muted">Not required</span>'
            : row.note
              ? '<button class="snippet" data-note="' +
                escape(row.id) +
                '">' +
                escape(
                  row.note
                    .replace(/^SIMULATED ONLY — no experiment ran. /, "")
                    .replace(/^SIMULATED EVIDENCE ONLY\s*—\s*/i, ""),
                ) +
                "</button>"
              : '<span class="muted" title="' +
                escape(row.need || "Signed evidence") +
                '">Pending</span>'
        }</td>
        <td>${mine && row.signers.some((s) => s.name === operator && s.packets?.evidence) ? '<span class="your-turn">Yours</span>' : ""}${rowSignatures(row, true, day)}</td>
        <td class="arrow">›</td></tr>`;
}
// Yours first: waiting for you, then the others you sign, then everyone else's.
const isMine = (row) => active.managed && row.signers.some((s) => s.name === operator);
const mineRank = (row) => (needsMySignature(row) ? 0 : isMine(row) ? 1 : 2);
const promiseSorts = new Map();
function sortPromiseValue(p, key) {
  const signatures = (evidence) =>
    p.signers
      .map((s) => {
        const d = signerDecision(p, s, evidence);
        return s.name + " " + d.label + " " + (d.time || "");
      })
      .join(" ");
  switch (key) {
    case "id":
      return p.id;
    case "promise":
      return p.summary || p.text;
    case "due":
      return phases[due(p)];
    case "promiseSignatures":
      return signatures(false);
    case "outcome":
      return outcome(p).replace(/<[^>]*>/g, "");
    case "evidence":
      return p.phase === "approval"
        ? "Not required"
        : p.note?.replace(/^SIMULATED (?:ONLY — no experiment ran\. |EVIDENCE ONLY\s*—\s*)/i, "") ||
            "Pending";
    case "evidenceSignatures":
      return p.phase === "approval" ? "N/A" : signatures(true);
  }
}
function latestDraft(r) {
  const draft = r.events.findLast((e) => e.kind === "wording" && e.version === r.version);
  if (!draft || !r.displayAliases) return draft;
  return {
    ...draft,
    items: draft.items.map((item) => ({
      ...item,
      title: displayText(item.title, r),
      promise: displayText(item.promise, r),
      need: displayText(item.need, r),
      example: displayText(item.example, r),
    })),
  };
}
function draftText(item) {
  return (
    '<div class="draft-text"><p>' +
    escape(describe(item.promise)) +
    "</p>" +
    (item.need
      ? "<h3>Evidence needed</h3><p>" +
        escape(describe(item.need)) +
        "</p><h3>Simulated example</h3><p>" +
        escape(describe(item.example)) +
        "</p>"
      : '<p class="sub">Evidence not required</p>') +
    "</div>"
  );
}
function previewDraft(draft) {
  const entries = new Map(draft.items.map((item) => [item.id, item]));
  panel(
    "Draft promises and evidence",
    '<div id="wording"><p>' +
      escape(active.title) +
      " · " +
      quantity(entries.size, "promise") +
      '</p><p class="alert">These are unsigned drafts with simulated examples. All decisions still apply to the original wording.</p>' +
      active.rows
        .map((p) => {
          const item = entries.get(p.id);
          return (
            '<section class="draft-row"><div><h3>' +
            escape(p.id) +
            " · " +
            phases[p.phase] +
            "</h3><h2>" +
            escape(item.title) +
            '</h2><p class="sub">' +
            escape(p.signers.map((s) => personLabel(s.name, p)).join(", ")) +
            "</p></div><div>" +
            draftText(item) +
            "<details><summary>Compare with original</summary><p>" +
            escape(p.text) +
            "</p>" +
            (p.note ? "<p>" + escape(p.note) + "</p>" : "") +
            sourceText(p) +
            "</details></div></section>"
          );
        })
        .join("") +
      "</div>",
    button("backToRegister", "Back to experiment", "primary"),
  );
  $("backToRegister").onclick = () => drawer.close();
}

function detail() {
  const r = active;
  const reviewing =
    !r.managed &&
    r.demo &&
    r.events.some((e) => e.kind === "extract") &&
    !r.events.some((e) => e.kind === "request");
  const notice = reviewing
    ? "Step 1 · Review promises and signers · Simulation"
    : r.draft
      ? "Changes in review"
      : r.notice;
  const day = signatureDay(r.rows);
  const dateLabel = day ? shortDay(day) + " UTC" : "UTC";
  const hasMine = r.rows.some(isMine);
  if (!promiseSorts.has(r.id)) promiseSorts.set(r.id, { key: null, descending: false });
  const sort = promiseSorts.get(r.id);
  const columns = {
    id: "ID",
    promise: r.rows.some((x) => x.summary) ? "Promise title" : "Promise",
    due: "Due",
    promiseSignatures: "Promise signatures · " + dateLabel,
    outcome: "Outcome",
    evidence: "Evidence",
    evidenceSignatures: "Evidence signatures · " + dateLabel,
  };
  function comparePromises(a, b) {
    if (!sort.key)
      return (
        mineRank(a) - mineRank(b) || titleOrder.compare(a.id, b.id)
      );
    // Either signature column keeps yours on top, in both directions.
    if (/Signatures$/.test(sort.key) && mineRank(a) !== mineRank(b)) return mineRank(a) - mineRank(b);
    const order = titleOrder.compare(sortPromiseValue(a, sort.key), sortPromiseValue(b, sort.key));
    return (sort.descending ? -order : order) || titleOrder.compare(a.id, b.id);
  }
  const prior = r.rows.filter((p) => p.phase === "before");
  const after = r.rows.filter((p) => p.phase === "post");
  const evidenceProgress = (rows) =>
    count(rows, done) +
    " of " +
    rows.length +
    " evidence item" +
    (rows.length === 1 ? "" : "s") +
    " verified";
  const draft = latestDraft(r);
  const next = r.managed && nextTask(r);
  const requests = r.rows.reduce((n, p) => n + (p.deletion ? 1 : p.request?.names?.length || 0), 0);
  const gates = [
    [
      "Ready to run",
      r.pre,
      signed(r) +
        " of " +
        allSigners(r).length +
        " signatures" +
        (prior.length ? "<br>" + evidenceProgress(prior) : ""),
    ],
    [
      "Fully complete",
      r.post,
      r.simulationComplete
        ? "Simulation verified only"
        : !r.finished
          ? "No completed run"
          : after.length
            ? evidenceProgress(after)
            : r.post
              ? "Run recorded"
              : "Review earlier signatures",
    ],
  ];
  const match = {
    all: () => true,
    before: (p) => p.phase !== "post",
    post: (p) => p.phase === "post",
    missing: (p) => p.deletion || p.request || !done(p),
  };
  const link = /^[\w-]+$/.test(r.doc)
    ? `<a target="_blank" rel="noreferrer" href="https://docs.google.com/document/d/${r.doc}/edit">Google Doc ↗</a>`
    : "";
  main.innerHTML = `<div class="heading"><div class="title"><h1 class="clip" title="${escape(r.title)}">${escape(r.title)}</h1>
        ${sub("Register v" + r.version + " · " + notice)}${draft ? button("previewDraft", "Preview draft") : ""}${r.managed ? button("planInfo", "Plan") : ""}</div>
        ${next ? experimentStatus(r, next) + workflowBar(next) : `<div class="gates" role="group" aria-label="Status"><span class="status-label">Status</span>${gates.map(([title, yes, info], i) => `<button title="${i ? "See evidence and signatures required after the run" : "See evidence and signatures required before the run"}" class="gate ${yes ? "passed" : i && !r.finished ? "later" : "incomplete"}" data-check="${i}"><div style="text-align:left"><b>${title}</b><small>${info}</small></div>${flag(yes, i && !r.finished)}</button>`).join("")}</div>`}</div><div class="box"><div class="tools"><div class="filters">${Object.entries(
          {
            all: "All promises",
            before: "Before run",
            post: "After run",
            missing: "Open",
          },
        )
          .map(
            ([k, v]) =>
              `<button data-filter="${k}" class="${k === "all" ? "active" : ""}">${v} <span>${count(r.rows, match[k])}</span></button>`,
          )
          .join("")}</div>
        <div class="actions">${search}<button id="history" title="Changes, evidence and signed decisions for this experiment (H)">Experiment history</button>${link}${r.managed && (!requests || ["waiting", 3, 5, 8].includes(next.step)) ? "" : button("queue", "Requests (" + requests + ")")}${(r.editable || r.imported) && (!r.managed || r.plan) ? '<button id="add" class="secondary" title="Add a promise (+ or N)" aria-keyshortcuts="Plus Shift+= N">+ Promise</button>' : ""}</div></div>
        <div class="scroll"><table class="sortable register"><colgroup><col class="id-col"><col><col style="width:86px"><col class="signed-col"><col style="width:129px"><col style="width:14%"><col class="signed-col"><col style="width:23px"></colgroup>
        <thead><tr>${sortHeaders(columns, sort)}<th></th></tr></thead>
        <tbody id="body"></tbody></table></div>
        <div class="historyline"><button id="changes">Edited &amp; deleted (${r.history.length})</button>
        <span class="clip">${escape(r.history.length ? lastChange(r.history.at(-1)) : "No changes to this register")}</span><span class="space"></span>
        <span class="clip">Checked ${date(r.checked)} UTC</span><button id="checks">Check details ›</button></div></div>
        <div id="log">${[...r.history]
          .reverse()
          .filter((c) => c.new === null)
          .map(
            (c) =>
              `<div class="removed"><span class="tag bad">${escape(c.id)} deleted</span>
         <del class="clip" title="${escape(c.text)}">${escape(c.text)}</del>
         <span class="clip muted">${escape(c.reason)}</span><time>${date(c.at)} UTC</time></div>`,
          )
          .join("")}</div>`;
  const update = bindTable(
    (q) =>
      r.rows
        .filter(
          (p) =>
            match[filter](p) &&
            [
              p.id,
              p.text,
              p.summary,
              p.note,
              p.need,
              p.outcome,
              ...(p.clauses || []).flatMap((k) => [k, r.sources?.[k]]),
              ...p.signers.map((s) => s.name),
            ]
              .join(" ")
              .toLowerCase()
              .includes(q),
        )
        .sort(comparePromises)
        .map((row) => registerRow(row, day)),
    (id) => inspect(r.rows.find((p) => p.id === id)),
  );
  bindSort(sort, update);
  main.querySelectorAll("[data-filter]").forEach(
    (b) =>
      (b.onclick = (event) => {
        filter = b.dataset.filter;
        if (event && filter === "all" && hasMine) {
          sort.key = null;
          sort.descending = false;
          main.querySelector("[aria-sort]")?.removeAttribute("aria-sort");
        }
        main
          .querySelectorAll("[data-filter]")
          .forEach((item) => item.classList.toggle("active", item === b));
        update();
      }),
  );
  main.querySelectorAll("[data-check], #checks").forEach((b) => (b.onclick = checks));
  if (r.managed) {
    $("nextTask").onclick = doNext;
  }
  if ($("planInfo")) $("planInfo").onclick = () => workflowStep(0);
  if ($("previewDraft")) $("previewDraft").onclick = () => previewDraft(draft);
  $("changes").onclick = changes;
  $("history").onclick = () => timeline();
  if ($("add")) $("add").onclick = () => promiseForm();
  if ($("queue")) $("queue").onclick = queue;
}
// Each new panel owns its letters. Reserve initials before assigning fallbacks.
// One key map per scope. Menus and dialogs never share active accelerators.
const controls = 'button, a[href], summary, input[type="file"], input[type="checkbox"]';
const preferredKeys = {
  brand: "b",
  home: "x",
  people: "p",
  activity: "a",
  who: "i",
  shortcuts: "?",
  refresh: "shift+r",
  newDoc: "d",
  add: "+",
  history: "h",
  keyHistory: "h",
  checks: "k",
  changes: "t",
  queue: "q",
  nextTask: "w",
  continueTask: "w",
  uploadKey: "u",
  newPair: "g",
  close: "escape",
  edit: "e",
  comment: "c",
  approveOne: "a",
  skipOne: "s",
  declineOne: "d",
  cancel: "c",
  back: "c",
  cancelKey: "c",
};
const keyMaps = { page: new Map(), panel: new Map() };
let prefix = "",
  prefixTimer;
function clearPrefix() {
  clearTimeout(prefixTimer);
  prefix = "";
  document
    .querySelectorAll(".shortcut-match")
    .forEach((el) => el.classList.remove("shortcut-match"));
}
function keyLabel(k) {
  return k === "escape" ? "Esc" : k === "shift+r" ? "⇧R" : k.toUpperCase();
}
function decorateKey(control, k) {
  const el = control.labels?.[0] || control;
  if (
    control.dataset.mnemonic === k &&
    (el.querySelector("u.hot") || el.dataset.hint || ["close", "shortcuts"].includes(control.id))
  )
    return;
  el.querySelectorAll("u.hot").forEach((u) => u.replaceWith(u.textContent));
  el.querySelectorAll(".shortcut-word").forEach((v) => v.replaceWith(v.textContent));
  el.normalize();
  delete el.dataset.hint;
  control.dataset.mnemonic = k;
  if (k.length > 1 && k.startsWith("j")) {
    control.removeAttribute("aria-keyshortcuts");
    control.setAttribute("aria-description", "Type " + keyLabel(k));
  } else {
    control.removeAttribute("aria-description");
    control.setAttribute(
      "aria-keyshortcuts",
      k === "escape" ? "Escape" : k === "shift+r" ? "Shift+R" : k.toUpperCase(),
    );
  }
  if (["close", "shortcuts"].includes(control.id)) return;
  if (["nextTask", "continueTask"].includes(control.id)) {
    el.dataset.hint = keyLabel(k);
    return;
  }
  const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let node; (node = walk.nextNode());) {
    if (k.length !== 1 || control.matches(".snippet,.picker-toggle")) break;
    const text = node.textContent;
    const pos = text.toLowerCase().indexOf(k);
    if (pos < 0) continue;
    const group = document.createElement("span"),
      letter = document.createElement("u");
    group.className = "shortcut-word";
    letter.className = "hot";
    letter.textContent = text[pos];
    group.append(text.slice(0, pos), letter, text.slice(pos + 1));
    node.replaceWith(group);
    return;
  }
  el.dataset.hint = keyLabel(k);
}
function mapKeys(panelScope) {
  const scope = panelScope ? drawer : document;
  const map = panelScope ? keyMaps.panel : keyMaps.page;
  map.clear();
  const available = [...scope.querySelectorAll(controls)].filter(
    (el) =>
      !el.hidden &&
      !el.closest("[hidden], .walk") &&
      (panelScope || !drawer.contains(el)) &&
      el.getAttribute("aria-disabled") !== "true",
  );
  const used = new Set(panelScope ? ["j"] : ["j", "n", "e", "c", "v", "f"]);
  if (!panelScope && active?.managed && !$("queue")) used.add("q");
  const assign = (el, k) => {
    used.add(k);
    map.set(k, el);
    decorateKey(el, k);
  };
  const remaining = [];
  for (const el of available) {
    const k =
      (el.dataset.sort === "id" ? "d" : null) ||
      preferredKeys[el.id] ||
      (!panelScope && el.matches("a") ? "g" : "");
    if (k && !used.has(k)) assign(el, k);
    else remaining.push(el);
  }
  const counts = new Map();
  const groupFor = (el) => el.textContent.split(/[·(]/, 1)[0].trim();
  for (const el of remaining)
    if (el.matches("summary")) counts.set(groupFor(el), (counts.get(groupFor(el)) || 0) + 1);
  const numbered = [];
  const candidates = [];
  for (const el of remaining) {
    const text = (el.labels?.[0] || el).textContent.trim().toLowerCase();
    if (
      el.matches(".snippet,[data-pick],[data-download],[data-cover],[data-review],[data-open]") ||
      (el.matches("summary") && counts.get(groupFor(el)) > 1)
    ) {
      numbered.push(el);
      continue;
    }
    const letters = el.matches(".picker-toggle") ? el.id.toLowerCase() : text;
    candidates.push({
      el,
      text: letters,
      priority: el.matches(".primary")
        ? 0
        : el.matches("[data-sort],.picker-toggle,summary")
          ? 2
          : 1,
    });
  }
  candidates.sort((a, b) => a.priority - b.priority);
  for (const { el, text } of candidates) {
    const k = [...text].find((c) => /[a-z]/.test(c) && !used.has(c));
    if (k) assign(el, k);
    else numbered.push(el);
  }
  const width = String(numbered.length).length;
  numbered.forEach((el, i) => assign(el, "j" + String(i + 1).padStart(width, "0")));
}
function setPanelKeys() {
  mapKeys(true);
}
// Rebuild after live filtering, identity changes, async results and form insertion.
const watchKeys = new MutationObserver((changes) => {
  if (
    !changes.some(
      (m) =>
        (m.type === "attributes" && m.target.querySelector(controls)) ||
        m.target.closest?.(controls) ||
        [...m.addedNodes, ...m.removedNodes].some(
          (n) => n.nodeType === 1 && (n.matches(controls) || n.querySelector(controls)),
        ),
    )
  )
    return;
  watchKeys.disconnect();
  mapKeys(false);
  if (drawer.open) setPanelKeys();
  observeKeys();
});
function observeKeys() {
  watchKeys.observe(document.body, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ["hidden", "aria-disabled"],
  });
}
observeKeys();
function shortcutVisible(el) {
  if (!el?.isConnected || el.disabled || !el.getClientRects().length) return false;
  // Collapsed details can retain layout boxes. Only their own summary is reachable.
  const parent = el.matches("summary") ? el.parentElement?.parentElement : el.parentElement;
  return !parent?.closest("details:not([open])") && (!el.checkVisibility || el.checkVisibility());
}
function invokeShortcut(e, key) {
  const map = drawer.open ? keyMaps.panel : keyMaps.page;

  if (prefix || key === "j") {
    if (key === "escape" && prefix) {
      clearPrefix();
      e.preventDefault();
      return true;
    }
    if (key === "j" || /^\d$/.test(key)) {
      e.preventDefault();
      if (e.repeat) return true;
      const code = key === "j" ? "j" : prefix + key;
      clearPrefix();
      const match = map.get(code);
      if (shortcutVisible(match)) {
        match.click();
        return true;
      }
      const options = [...map].filter(([k, el]) => k.startsWith(code) && shortcutVisible(el));
      if ([...map.keys()].some((k) => k.startsWith("j") && k.length > code.length)) {
        prefix = code;
        for (const [, el] of options) el.classList.add("shortcut-match");
        prefixTimer = setTimeout(clearPrefix, 3000);
      }
      return true;
    }
    clearPrefix();
  }
  const target = map.get(e.shiftKey && key === "r" ? "shift+r" : key);
  if (!shortcutVisible(target)) return false;
  e.preventDefault();
  if (!e.repeat) {
    if (target.matches("summary")) target.focus();
    target.click();
  }
  return true;
}
function handlePanelKey(e, key) {
  if (key === "arrowdown" || key === "arrowup") {
    const items = [
      ...drawer.querySelectorAll("[data-pick],[data-open],[data-review],[data-download],summary"),
    ].filter(shortcutVisible);
    if (!items.length) return;
    e.preventDefault();
    const i = items.indexOf(document.activeElement);
    items[key === "arrowdown" ? Math.min(i + 1, items.length - 1) : Math.max(i - 1, 0)].focus();
    return;
  }
  const alias = key === "delete" && "remove";
  const target = alias ? drawer.querySelector("#" + alias) : null;
  if (shortcutVisible(target)) {
    e.preventDefault();
    target.click();
  }
}

function panel(title, content, actions = "", showIdentity = true) {
  clearPrefix();
  clearTimeout(timer);
  $("toast").hidden = true;
  hover.hidden = true;
  drawer.innerHTML = `<div class="panelhead"><h2 id="panelTitle">${escape(title)}</h2><span class="space"></span>${closeBtn}</div>
        <div class="panelbody">${managed && operator && showIdentity ? sub(actingAs() + (teamGateway ? " · authenticated" : " · self-reported")) : ""}${content}</div>${actions ? '<div class="panelend">' + actions + "</div>" : ""}`;
  $("close").onclick = () => drawer.close();
  if (managed && !operator) {
    $("close").hidden = true;
    drawer.oncancel = (e) => e.preventDefault();
  } else drawer.oncancel = null;
  setPanelKeys();
  if (!drawer.open) drawer.showModal();
  $("close").focus();
}
drawer.onclick = (e) => {
  if (
    !busy &&
    (!managed || operator) &&
    e.target === drawer &&
    e.detail > 0 &&
    e.clientX < drawer.getBoundingClientRect().left
  )
    $("close").click();
};
function lastChange(c) {
  return c.id + (c.new === null ? " deleted" : " edited") + " · " + c.reason;
}
function changes() {
  panel(
    "Edited & deleted",
    [...active.history]
      .reverse()
      .map(
        (c) => `<section>
        <div class="flex">${pill(c.new === null ? "bad" : "before", c.id + (c.new === null ? " deleted" : " edited"))}<time>${date(c.at)} UTC</time></div>
        <p class="sub">${escape(c.reason)}</p><br><h3>Previous promise · ${escape(c.owners)}</h3><p>${escape(c.text)}</p>
        ${c.need ? sub(c.phase + " · " + c.need) : ""}
        ${c.new ? "<br><h3>Replacement</h3><p>" + escape(c.new) + "</p>" : ""}
        ${c.original ? "<details><summary>Prior signatures and evidence</summary>" + signatures(c.original) + "<p>" + escape(c.original.note) + "</p></details>" : ""}
        </section>`,
      )
      .join("") || "No edits or deletions recorded.",
    '<button id="seeHistory">Experiment history</button>',
  );
  $("seeHistory").onclick = () => timeline();
}
function checks() {
  const r = active;
  const before = r.rows.filter((row) => row.phase === "before"),
    after = r.rows.filter((row) => row.phase === "post");
  const evidenceCount = (rows) => {
    const signers = rows.flatMap((p) => p.signers);
    return count(signers, (s) => s.result) + " of " + signers.length + " " + "evidence signatures";
  };
  const tool = (i, label) =>
    r.managed ? '<button data-step="' + i + '">' + label + "</button> " : "";
  panel(
    r.post ? "Final report" : r.imported ? "Saved record" : "Check details",
    `<section><h3>Ready to run</h3>${flag(r.pre)}
        <p>Sign every promise. Verify the required evidence before the run.</p>
        <p>${signed(r)} of ${allSigners(r).length} promise signatures<br>${count(before, done)} of ${before.length} evidence items verified<br>${evidenceCount(before)}</p>
        ${tool(2, "Review promises")}${before.length && (r.imported || r.promisesSigned) ? tool(4, "Before run · Evidence") : ""}${!r.imported && r.plan ? tool(6, "Recheck readiness") : ""}</section>
        <section><h3>Fully complete</h3>${flag(r.post, !r.finished)}
        <p>Record the finish time and verify all required evidence and signatures.</p>
        <p>${count(after, done)} of ${after.length} evidence items verified<br>${evidenceCount(after)}</p>
        ${r.imported || r.runRecord ? tool(7, "After run · Evidence") : ""}${!r.imported && r.runRecord ? tool(9, "Recheck completion") : ""}</section>
        <section><h3>Run details · UTC</h3>${tool(0, "Plan and working copy")}<p>Register read &nbsp; ${date(r.read)}<br>Checked &nbsp; ${date(r.checked)}<br>Readiness verified &nbsp; ${date(r.readyCheck)}<br>Started &nbsp; ${date(r.started)}<br>Finished &nbsp; ${date(r.finished)}</p>
        <p class="sub">${escape(r.notice)}</p>
        ${r.runRecord ? jsonBlock("Run record", r.runRecord) : ""}

        ${r.post_issue ? "<p>" + escape(r.post_issue) + "</p>" : ""}
        ${r.blockers.map((msg) => "<p>" + escape(msg) + "</p>").join("")}</section>`,
    (r.imported ? button("revise", "Start new revision") : "") +
      button("reportHistory", "Experiment history", r.post ? "primary" : ""),
  );
  if ($("revise")) $("revise").onclick = revisionForm;
  $("reportHistory").onclick = () => timeline();
  drawer
    .querySelectorAll("[data-step]")
    .forEach((b) => (b.onclick = () => workflowStep(+b.dataset.step)));
}
function signatures(row) {
  return (
    row.signers
      .map(
        (s) => `<div class="signer"><b>${escape(personLabel(s.name, row))}</b>
        ${signedBy(s, false) ? sub("Promise signed by " + signedBy(s, false)) : ""}
        ${signedBy(s, true) ? sub("Evidence signed by " + signedBy(s, true)) : ""}
        <div class="flex">${state(s.status === "approved" ? "good" : s.status === "rejected" ? "bad" : "wait", s.status === "approved" ? "Promise signed" : s.status === "stale" ? "New signature required" : s.status === "rejected" ? "Promise declined" : "Promise pending")}
        <small>${s.at ? stamp(s.at) : s.status === "approved" ? "Time unavailable" : ""}</small></div>
        ${row.phase === "approval" ? "" : `<div class="flex">${state(row.outcome === "simulated" ? "before" : s.result === "fulfilled" ? "good" : s.result || s.resultAt ? "bad" : "wait", s.result ? (row.outcome === "simulated" ? "Simulated signature · " : "Evidence signed · ") + s.result : s.resultAt ? "Evidence declined" : "Evidence pending")}<small>${s.resultAt ? stamp(s.resultAt) : s.result ? "Time unavailable" : ""}</small></div>`}</div>`,
      )
      .join("") || "No signers assigned"
  );
}

const stamp = (t) =>
  t && Number.isFinite(Date.parse(t))
    ? (/^\d{4}-\d{2}-\d{2}T[\d:.]+Z$/.test(t) ? t : new Date(t).toISOString())
        .replace("T", " ")
        .replace("Z", " UTC")
    : "Not recorded";
const button = (id, label, cls = "") =>
  `<button id="${id}" class="${cls}">${escape(label)}</button>`;
const label = (id, title) => `<label for="${id}">${escape(title)}</label>`;
const area = (id, title, value = "", rows = 3) =>
  label(id, title) + `<textarea rows="${rows}" id="${id}">${escape(value)}</textarea>`;
const input = (id, title, value = "") =>
  label(id, title) + `<input id="${id}" value="${escape(value)}">`;
const options = (id, title, pairs, selected) =>
  label(id, title) +
  `<select id="${id}">${pairs.map(([k, v]) => `<option value="${escape(k)}" ${k === selected ? "selected" : ""}>${escape(v)}</option>`).join("")}</select>`;
const jsonBlock = (title, v) =>
  `<details><summary>${escape(title)}</summary><pre>${escape(JSON.stringify(v, null, 2))}</pre></details>`;
const when = (title, person, at) =>
  `<p class="sub">${escape(title)} · ${escape(person && [...demoPeople, ...directoryUsers].some((p) => p.name === displayActor(person)) ? personLabel(displayActor(person)) : displayActor(person) || "Unknown")} · ${escape(person === "Unknown (batch)" ? date(at) + " UTC" : stamp(at))}</p>`;
function record(p) {
  const req = p.evidenceRequest || p.fulfillmentRequest;
  if (!req && !p.record && !p.note && !p.outcome && !p.signers.some((s) => s.result || s.resultAt))
    return "<section><h3>Evidence</h3><p>No evidence recorded yet.</p></section>";
  return `<section><h3>Evidence · ${escape(p.record?.id || "Imported record")}</h3>
    ${outcome(p)}${when("Recorded", p.record?.actor, p.record?.at)}
    ${when("Requested", req?.actor, req?.at)}
    <p>${escape(describe(p.note || "No evidence recorded"))}</p>
    ${p.signers.map((s) => when(signerDecision(p, s, true).label, signedBy(s, true) || personLabel(s.name, p), s.resultAt)).join("")}</section>`;
}
function timeline(id) {
  const r = active,
    all = [...r.events].reverse();
  const events = id ? all.filter((e) => e.id === id || e.ids?.includes(id)) : all;
  panel(
    id ? id + " history" : "Experiment history",
    `<section><h3>${escape(r.title)} · UTC</h3>
    ${input("eventSearch", "Filter by promise, actor, evidence or action")}
    ${!r.managed && r.demo && !r.events.some((e) => e.kind === "extract") ? '<p class="sub">Batch requests use the Doc timeline. Signing times come from individual records when available.</p>' : ""}</section>
    <section class="timeline" id="entries"></section>`,
    button("download", "Export audit JSON") +
      button("seeChanges", "Edited & deleted") +
      (id ? button("allEvents", "Experiment history") : ""),
  );
  const draw = () => {
    const q = $("eventSearch").value.toLowerCase();
    $("entries").innerHTML =
      events
        .filter((e) =>
          (displayText(JSON.stringify(e)) + activityLabel(e)).toLowerCase().includes(q),
        )
        .map(
          (e) =>
            `<div class="event"><time>${escape(stamp(e.at))}</time><p>${escape(displayText(e.message))}</p>
      <small>${escape(displayText(e.identity || (e.actor ? activityLabel(e) : "Imported activity")))}${e.seq ? " · #" + e.seq : ""}</small>
      ${e.reason ? "<p>" + escape(displayText(e.reason)) + "</p>" : ""}
      ${e.kind ? jsonBlock("Full record · before and after", e) : jsonBlock("Source details", e)}</div>`,
        )
        .join("") || "No matching events.";
  };
  draw();
  choices(
    "eventSearch",
    events.flatMap((e) => [e.id, displayActor(e.actor), e.kind, ...(e.ids || [])]),
  );
  $("eventSearch").oninput = () => {
    draw();
    setPanelKeys();
  };
  setPanelKeys();
  $("seeChanges").onclick = changes;
  if (id) $("allEvents").onclick = () => timeline();
  $("download").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob(
        [
          JSON.stringify(
            { exportedAt: new Date().toISOString(), ...(originalRegisters.get(r) || r) },
            null,
            2,
          ),
        ],
        {
          type: "application/json",
        },
      ),
    );
    a.download = "asexec-" + r.id + "-audit.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
}
const requestLabel = (type) => (type === "fulfillment" ? "evidence" : type);
function queue() {
  const rows = active.rows.filter(
    (p) => p.request || p.deletion || (!active.managed && requestType(p)),
  );
  const mine = rows.filter(
    (p) => p.deletion?.role === operator || p.request?.names?.includes(operator),
  );
  const list = (items) =>
    items
      .map(
        (
          p,
        ) => `<section><h3>${escape(p.id)} · ${escape(p.deletion ? "Deletion" : requestLabel(p.request?.type || requestType(p)))}</h3><p>${escape(p.text)}</p>
   <p class="sub">${escape(p.deletion ? personLabel(p.deletion.role, p) : p.request?.names.map((n) => personLabel(n, p)).join(", ") || "Ready to request")}</p>
   <button data-pick="${escape(p.id)}">${p.request || p.deletion ? "Review" : "Open promise"}</button></section>`,
      )
      .join("");
  panel(
    "Signature requests",
    active.managed
      ? (active.imported
          ? "<p>Imported decisions are preserved in History. Start a new revision to request fresh signatures.</p>"
          : "") +
          "<h3>Your requests · " +
          escape(operator) +
          " (" +
          mine.length +
          ")</h3>" +
          (list(mine) || "<p>No pending decisions assigned to you.</p>") +
          '<details id="allPending" ' +
          (mine.length ? "" : "open") +
          "><summary>All pending requests (" +
          rows.length +
          ")</summary>" +
          (list(rows) || "<p>No requests due.</p>") +
          "</details>"
      : list(rows) || "<p>No requests due.</p>",
  );
  drawer
    .querySelectorAll("[data-pick]")
    .forEach((b) => (b.onclick = () => inspect(rows.find((p) => p.id === b.dataset.pick))));
}

function recordDetails(p) {
  const draft = latestDraft(active)?.items.find((item) => item.id === p.id);
  const d = p.deletion,
    req = p.request;
  const editable = (active.editable || active.imported) && !d;
  return `<section>
    <p class="sub">${phaseHelp[p.phase]}</p>
    ${draft ? '<details class="original"><summary>Original promise for signatures</summary><p>' + escape(p.text) + "</p></details>" : ""}
    ${p.promiseRequest ? when("Promise signatures requested", p.promiseRequest.actor, p.promiseRequest.at) : ""}</section>
    ${draft ? '<details class="draft-comparison"><summary>Unsigned draft and simulated example</summary>' + draftText(draft) + "</details>" : ""}
    ${p.phase !== "approval" ? "<section><h3>Evidence required</h3><p>" + escape(describe(draft?.need || p.need || "Signed evidence")) + "</p></section>" + record(p) : ""}
    <section><h3>Signatures</h3>${signatures(p)}
    ${req ? `<div class="alert">${escape(requestLabel(req.type))} signatures requested from ${escape(req.names.map((n) => personLabel(n, p)).join(", "))}${when("Requested", req.actor, req.at)}</div>` : ""}
    ${
      req && !active.managed && active.demo && !d
        ? options(
            "role",
            "Review as demo signer",
            req.names.map((n) => [n, personLabel(n, p)]),
          ) +
          '<div class="actions">' +
          button("sign", "Sign (demo)", "primary") +
          button("refuse", "Decline") +
          "</div>"
        : ""
    }
    </section>
    <section>${editable ? button("comment", "Comment") : ""} ${button("rowHistory", "Promise history")}
    ${(active.currentComments || active.events)
      .filter((e) => e.id === p.id && (!e.kind || e.kind === "comment"))
      .map(
        (e) =>
          when("Comment", e.actor, e.at) +
          "<p>" +
          escape(displayText(e.reason)) +
          "</p>" +
          (e.editedAt ? when("Edited", e.editedBy, e.editedAt) : ""),
      )
      .join(
        "",
      )}${jsonBlock("All record fields", originalRegisters.get(active)?.rows.find((row) => row.id === p.id) || p)}</section>
`;
}
function bindRecord(p, resume) {
  if ($("rowHistory")) $("rowHistory").onclick = () => timeline(p.id);
  if ($("comment"))
    $("comment").onclick = () =>
      form(
        p,
        "Comment on " + p.id,
        "<p>" +
          escape(p.text) +
          "</p>" +
          area("note", "Comment") +
          '<p class="sub">Saved to this promise and History. No signatures change.</p>',
        "Save comment",
        () => ({ kind: "comment", note: $("note").value }),
      );
  const edit = (open) => () => {
    open(p);
    if (resume) $("back").onclick = resume;
  };
  if ($("edit")) $("edit").onclick = edit(promiseForm);
  if ($("remove")) $("remove").onclick = () => deleteForm(p);
  if ($("result")) $("result").onclick = edit(resultForm);
  if ($("deleteEvidence"))
    $("deleteEvidence").onclick = () =>
      form(
        p,
        "Remove evidence · " + p.id,
        "<p>The evidence and its signatures will stop counting. History keeps the original record.</p>" +
          area("reason", "Reason for removal"),
        "Remove evidence",
        () => ({ kind: "deleteEvidence", reason: $("reason").value }),
      );
}
function editControls(p, showDelete = true) {
  return (active.editable || active.imported) && !p.deletion
    ? (showDelete ? button("remove", "Delete…", "danger") : "") + button("edit", "Edit")
    : "";
}
// Step through the promises in the order, filter and search the list shows right now.
function walk(id) {
  const ids = [...main.querySelectorAll("tr[data-id]")].map((tr) => tr.dataset.id);
  const at = ids.indexOf(id);
  if (at < 0 || ids.length < 2) return;
  markSelection(at, true);
  const nav = document.createElement("span");
  nav.className = "walk";
  nav.innerHTML =
    '<button id="previousPromise" aria-label="Previous promise" aria-keyshortcuts="ArrowLeft" title="Previous promise (←)">←</button><small>' +
    (at + 1) +
    " of " +
    ids.length +
    '</small><button id="nextPromise" aria-label="Next promise" aria-keyshortcuts="ArrowRight" title="Next promise (→)">→</button>';
  drawer.querySelector(".panelhead .space").after(nav);
  for (const [name, to] of [
    ["previousPromise", ids[at - 1]],
    ["nextPromise", ids[at + 1]],
  ]) {
    $(name).disabled = !to;
    $(name).onclick = () => inspect(active.rows.find((p) => p.id === to));
  }
}
function inspect(p) {
  const draft = latestDraft(active)?.items.find((item) => item.id === p.id);
  const editable = (active.editable || active.imported) && !p.deletion;
  const report = active.managed
    ? p.phase === "post"
      ? active.canReport
      : editable && active.promisesSigned
    : editable || (active.canReport && p.phase === "post");
  const d = p.deletion,
    req = p.request;
  const declined =
    active.managed && p.signers.some((s) => s.status === "rejected" || (s.resultAt && !s.result));
  if (req && !d && !declined && needsMySignature(p) && req.names.includes(operator)) {
    const rest = active.rows.filter(
      (other) => other !== p && (req.type === "promise" || p.phase === other.phase),
    );
    return decisions(req.type, [p, ...rest], null, null, true);
  }
  const pending = d
    ? `<section><h3>Deletion pending · ${escape(personLabel(d.role, p))}</h3><p>${escape(d.reason)}</p>${when("Requested", d.actor, d.at)}
    ${active.demo && !active.managed ? '<p class="sub">Review as ' + escape(personLabel(d.role, p)) + ' in this simulation.</p><div class="actions">' + button("approveDelete", "Approve deletion", "danger") + button("declineDelete", "Decline") + "</div>" : active.managed ? "" : "<p>Waiting for the assigned signer’s local approval.</p>"}
    ${button("withdrawDelete", "Withdraw request")}</section>`
    : "";
  const extra = active.managed
    ? '<details id="reviewDetails"><summary>More details</summary>' +
      recordDetails(p) +
      "</details>"
    : recordDetails(p);
  panel(
    "Promise " + p.id,
    promiseCard(
      { ...p, text: draft?.promise || p.text },
      p.summary,
      (declined
        ? '<p class="alert">' +
          (p.signers.some((s) => s.status === "rejected")
            ? "Promise declined"
            : "Evidence declined") +
          "</p>"
        : "") + (p.note ? "<h3>Evidence</h3><p>" + escape(describe(p.note)) + "</p>" : ""),
    ) +
      pending +
      extra +
      errors(),
    (d && active.managed
      ? button("decideDelete", d.role === operator ? "Review deletion" : "View request", "primary")
      : "") +
      editControls(p) +
      (teamGateway && report && !d && p.note
        ? button("deleteEvidence", "Remove evidence…", "danger")
        : "") +
      (report && !d && p.phase !== "approval"
        ? button(
            "result",
            p.note ? "Edit evidence" : "Add evidence",
            active.managed && !req && !requestType(p) && !done(p) ? "primary" : "",
          )
        : "") +
      (req && active.managed && !d && !declined
        ? button(
            "reviewDecision",
            req.names.includes(operator) ? "Review & sign" : "Review pending signatures",
            "primary",
          )
        : (report || (editable && requestType(p) === "promise")) &&
            !d &&
            (!req || declined) &&
            requestType(p)
          ? button("request", "Request signatures", "primary")
          : ""),
    false,
  );
  walk(p.id);
  fitSource();
  if ($("reviewDecision"))
    $("reviewDecision").onclick = () => {
      const rest = active.rows.filter(
        (other) => other !== p && (req.type === "promise" || p.phase === other.phase),
      );
      decisions(req.type, req.names.includes(operator) ? [p, ...rest] : [p]);
    };
  if ($("decideDelete")) $("decideDelete").onclick = () => decisions("delete", [p]);
  bindRecord(p);
  if ($("request"))
    $("request").onclick = () =>
      active.managed
        ? reviewBatch(requestType(p) === "promise" ? "promise" : p.phase)
        : requestForm(p);
  for (const kind of ["approveDelete", "declineDelete", "withdrawDelete", "sign", "refuse"]) {
    if ($(kind))
      $(kind).onclick = () => {
        const role = $("role")?.value;
        const requestId = d?.id || req?.id;
        if (kind === "refuse") {
          form(
            p,
            "Decline " + p.id,
            sub(personLabel(role, p)) + area("reason", "Reason for declining"),
            "Decline",
            () => ({ kind, role, requestId, reason: $("reason").value }),
          );
          return;
        }
        save({ kind, id: p.id, role, requestId, reason: "" });
      };
  }
}
function form(p, title, body, action, submit) {
  panel(
    title,
    (active?.imported && !title.startsWith("Comment") ? revisionWarning() : "") +
      body +
      '<div class="alert" id="error"></div>',
    button("back", "Cancel") +
      '<span class="space"></span>' +
      button(
        "save",
        active?.imported && !title.startsWith("Comment")
          ? "Start revision & " + action.toLowerCase()
          : action,
        "primary",
      ),
  );
  $("back").onclick = () => (p ? inspect(p) : drawer.close());
  $("save").onclick = () => save({ id: p?.id, ...submit() });
  if (!active.managed && $("names")) formSuggestions();
  drawer.querySelector("textarea,input,select")?.focus();
}
function promiseForm(p) {
  if (active.managed) return managedPromise(p);
  form(
    p,
    p ? "Edit " + p.id : "Add promise",
    area("text", "Promise", p?.text) +
      (p
        ? area("reason", "Why is it changing?") +
          '<p class="sub">Changing the wording requires fresh signatures.</p>'
        : options("phase", "Due", Object.entries(phases), "before") +
          '<p class="sub" id="phaseHelp">' +
          phaseHelp.before +
          "</p>" +
          input("names", "Required signers, separated by commas") +
          '<div id="requirement">' +
          input("need", "Evidence required") +
          "</div>" +
          (active.demo ? "" : input("clauses", "Plan source labels, for example L1 C2"))),
    p ? "Save revision" : "Add promise",
    () => ({
      kind: p ? "edit" : "add",
      text: $("text").value,
      reason: $("reason")?.value,
      names: $("names")?.value,
      phase: $("phase")?.value,
      need: $("need")?.value,
      clauses: $("clauses")?.value,
    }),
  );
  if (!p) {
    $("phase").onchange = () => {
      $("requirement").hidden = $("phase").value === "approval";
      $("phaseHelp").textContent = phaseHelp[$("phase").value];
    };
  }
}
function resultForm(p) {
  form(
    p,
    "Record evidence · " + p.id,
    evidenceNotice() +
      `<p>${escape(p.text)}</p><p class="sub">Required · ${escape(p.need)}</p>` +
      options(
        "outcome",
        "Outcome",
        ["fulfilled", "violated", "blocked", "not verified"].map((v) => [v, v]),
        p.outcome,
      ) +
      area("note", "Observation and evidence", p.note, 7) +
      (p.note ? area("reason", "Why is the evidence changing?") : "") +
      '<p class="sub">Changing evidence clears earlier evidence signatures for this promise.</p>',
    active.managed ? "Save & request signatures" : "Save evidence",
    () =>
      active.managed
        ? {
            kind: "report",
            phase: p.phase,
            accept: true,
            entriesOnly: true,
            entries: [
              {
                id: p.id,
                note: $("note").value,
                outcome: $("outcome").value,
                reason: $("reason")?.value,
              },
            ],
          }
        : {
            kind: "result",
            note: $("note").value,
            outcome: $("outcome").value,
            reason: $("reason")?.value,
          },
  );
}
function requestForm(p) {
  const type = requestType(p);
  form(
    p,
    "Request " + requestLabel(type) + " signatures",
    `<h2>${escape(p.id)} · ${escape(p.text)}</h2>
    <p>${escape(
      p.signers
        .filter((s) => (type === "promise" ? s.status !== "approved" : !s.result))
        .map((s) => personLabel(s.name, p))
        .join(", "),
    )}</p>
    ${type === "fulfillment" ? record(p) : ""}<p class="alert">${active.demo ? "This adds a demo request to Requests. No messages are sent." : "Queue this for AsExec review. Use the local signing workflow to collect signatures."}</p>`,
    "Request signatures",
    () => ({ kind: "request" }),
  );
}
function deleteForm(p) {
  form(
    p,
    "Request deletion · " + p.id,
    `<p>${escape(p.text)}</p>` +
      options(
        "reviewer",
        "Approval required from",
        p.signers.map((s) => [s.name, personLabel(s.name, p)]),
      ) +
      area("reason", "Why should this promise be removed?") +
      '<p class="sub">The promise stays visible and completion is blocked until review. Approved deletions stay in history.</p>',
    "Request deletion",
    () => ({ kind: "delete", role: $("reviewer").value, reason: $("reason").value }),
  );
}
async function save(action) {
  if (active?.managed)
    return dispatch(
      active.imported && action.kind !== "comment" ? { ...action, startRevision: true } : action,
    );
  if (busy) return;
  busy = true;
  const r = active;
  try {
    let updated;
    if (preview) {
      updated = structuredClone(r);
      transition(updated, action, {
        actor: "Offline reviewer",
        at: new Date().toISOString(),
        seq: 1 + (r.serial || 0),
      });
      localStorage.setItem("asexec-v2", JSON.stringify(runs.map((x) => (x === r ? updated : x))));
    } else updated = await api({ ...action, run: r.id, revision: r.revision });
    runs[runs.indexOf(r)] = updated;
    drawer.close();
    openRun(updated.id);
    const p = updated.rows.find(
      (p) => p.id === (action.kind === "add" ? updated.rows.at(-1).id : action.id),
    );
    if (p) {
      markSelection(updated.rows.indexOf(p), true);
      inspect(p);
      const msg = $("error");
      msg.className = "sub";
      msg.textContent = "Saved in Experiment history";
    } else toast("Approved deletion recorded in Experiment history");
  } catch (e) {
    if ($("error")) $("error").textContent = e.message;
    else toast(e.message);
  } finally {
    busy = false;
  }
}
const hover = document.createElement("div");
hover.id = "hoverNote";
hover.hidden = true;
hover.role = "tooltip";
document.body.append(hover);
function wireEvidence() {
  hover.hidden = true;
  for (const b of main.querySelectorAll(".snippet")) {
    const p = active.rows.find((p) => p.id === b.dataset.note);
    const show = () => {
      hover.textContent = p.note;
      hover.hidden = false;
      const a = b.getBoundingClientRect();
      hover.style.left = Math.max(6, Math.min(a.left, innerWidth - hover.offsetWidth - 10)) + "px";
      hover.style.top =
        (a.bottom + hover.offsetHeight + 10 < innerHeight
          ? a.bottom + 5
          : Math.max(5, a.top - hover.offsetHeight - 5)) + "px";
    };
    b.onmouseenter = b.onfocus = show;
    b.onmouseleave = b.onblur = () => (hover.hidden = true);
    b.onclick = (e) => {
      e.stopPropagation();
      inspect(p);
    };
  }
}
function markSelection(n, scroll = false) {
  const rows = main.querySelectorAll("tr[data-id]");
  selection = Math.min(Math.max(n, 0), rows.length - 1);
  rows.forEach((r, i) => r.classList.toggle("picked", i === selection));
  if (scroll) rows[selection]?.scrollIntoView({ block: "nearest" });
}
const commands = {
  "↑ / ↓": "Select previous or next row",
  "← / →": "Previous or next promise, when one is open",
  "0–4": "Experiment stage filter",
  "Home / End": "First or last row",
  Enter: "Open row or activate focused control",
  "Enter / Space": "Sort by focused column or reverse its order",
  "/": "Search",
  D: "Add plan from Experiments",
  "0–9": "Plan, extract, request, sign promises, evidence and verification",
  A: "Workspace activity",
  I: "Switch person",
  W: "Follow Next on the experiment or review summary",
  "1–4": "All, before run, after run, open in legacy registers",
  "+ or N": "Add a promise (Shift and = on a US keyboard)",
  E: "Edit a promise or person",
  F: "Record evidence",
  V: "View evidence",
  C: "Comment on the selected promise",
  "Shift + Q": "Request signatures for the selected row",
  Q: "Requests",
  Delete: "Review deletion of a promise or person",
  "Underlined letter": "Activate the matching control outside text fields",
  "J then digits": "Type each key on a numbered button, including leading zeros",
  "↓ / ↑ in a field": "Open suggestions or move through choices. Enter selects.",
  "↑ / ↓ in a window": "Move between repeated actions or records",
  H: "Experiment history or People history",
  T: "Edited and deleted",
  K: "Check details",
  G: "Open Google Doc or generate a key pair on People",
  X: "Experiments",
  "Ctrl / ⌘ + Enter": "Submit form",
  B: "Experiments",
  P: "People & keys",
  U: "Upload your public key from People & keys",
  "Shift + R": "Refresh",
  Esc: "Close or leave search",
  "Tab / Shift + Tab": "Focus any control",
  "?": "Keyboard shortcuts",
};
const help = document.createElement("button");
help.id = "shortcuts";
help.textContent = "?";
help.title = "Keyboard shortcuts (?)";
$("refresh").before(help);
help.onclick = () =>
  panel(
    "Keyboard shortcuts",
    Object.entries(commands)
      .map(([key, v]) => `<div class="keyline"><span>${v}</span><kbd>${key}</kbd></div>`)
      .join(""),
  );
document.addEventListener("keydown", (e) => {
  if (managed && !operator && !drawer.open) {
    chooseOperator();
    return;
  }
  if (busy || e.defaultPrevented || e.altKey || e.isComposing) return;
  const key = e.key.toLowerCase();
  if (e.ctrlKey || e.metaKey) {
    if (!e.repeat && key === "enter" && drawer.open) {
      const save = drawer.querySelector("#save:not([hidden]), #updateSource:not([hidden])");
      if (shortcutVisible(save)) {
        e.preventDefault();
        save.click();
      }
    }
    return;
  }
  if (
    e.target.matches("textarea,input:not([type=file]):not([type=checkbox]),select") ||
    e.target.isContentEditable
  ) {
    clearPrefix();
    if (key === "escape" && !drawer.open) {
      e.target.blur();
      hover.hidden = true;
    }
    return;
  }
  const rowRequest = !drawer.open && active && e.shiftKey && key === "q";
  if (!rowRequest && invokeShortcut(e, key)) return;

  if (drawer.open) {
    if (
      e.key === "Enter" &&
      drawer.querySelector("#save") &&
      document.activeElement.id === "close"
    ) {
      e.preventDefault();
      return;
    }
    const step = { arrowleft: "previousPromise", arrowright: "nextPromise" }[key];
    if (step && $(step)) {
      e.preventDefault();
      $(step).click();
      return;
    }
    if (e.repeat) return;
    handlePanelKey(e, key);
    return;
  }
  const rows = main.querySelectorAll("tr[data-id]"),
    tr = rows[selection];
  const p = active?.rows.find((p) => p.id === tr?.dataset.id);
  if (["arrowup", "arrowdown", "home", "end"].includes(key)) {
    e.preventDefault();
    markSelection(
      { arrowup: selection - 1, arrowdown: selection + 1, home: 0, end: rows.length - 1 }[key],
      true,
    );
    rows[selection]?.focus({ preventScroll: true });
    return;
  }
  if (e.repeat) return;
  if (key === "enter" && !e.target.closest("button,a,tr,input")) {
    e.preventDefault();
    tr?.click();
    return;
  }
  if (key === "/") {
    e.preventDefault();
    $("search")?.focus();
    return;
  }
  if (key === "r" && e.shiftKey) {
    refresh();
    return;
  }
  if (active?.managed && key === "q" && !$("queue")) {
    if (nextTask(active).step === "waiting") return $("nextTask").click();
    return queue();
  }
  if (showingPeople()) {
    if (key === "escape") $("home").click();
    if (managed && tr && ["e", "delete"].includes(key)) {
      const person = [...demoPeople, ...directoryUsers].find((p) => p.public_key === tr.dataset.id);
      if (person) {
        noteInteraction((key === "e" ? "Edit " : "Delete ") + person.name + " · opened form");
        manageProfile(person, key === "e" ? "editPerson" : "deletePerson");
      }
    }
    return;
  }
  if (!active) {
    if ("01234".includes(key) && $("scope")) {
      $("scope").selectedIndex = Number(key);
      $("scope").dispatchEvent(new Event("change"));
    }
    return;
  }
  if (key === "+" || e.code === "NumpadAdd" || (e.shiftKey && key === "=")) {
    if ($("add")) {
      e.preventDefault();
      $("add").click();
    }
    return;
  }
  if (active.managed && /^\d$/.test(key)) {
    noteInteraction("Shortcut · " + workflow[+key][0]);
    return workflowStep(+key);
  }
  if ("1234".includes(key) && key.length === 1)
    main.querySelectorAll("[data-filter]")[Number(key) - 1]?.click();
  const cmd = !rowRequest && { n: "add" }[key];
  if (cmd) $(cmd)?.click();

  if (p && (rowRequest || ["delete", "e", "f", "v", "c"].includes(key))) {
    e.preventDefault();
    noteInteraction("Open row " + p.id);
    inspect(p);
    const c = rowRequest
      ? "request"
      : { c: "comment", delete: "remove", e: "edit", f: "result" }[key];
    if (c) $(c)?.click();
  }
});
refresh();
