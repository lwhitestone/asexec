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
const phases = { before: "Pre-run", post: "Post-run", approval: "Approval" };
const count = (rows, predicate) => rows.filter(predicate).length;
const approved = (row) => row.signers.length && row.signers.every((s) => s.status === "approved");
const allSigners = (r) => r.rows.flatMap((row) => row.signers);
const signed = (r) => count(allSigners(r), (s) => s.status === "approved");
const needed = (r) => r.rows.filter((row) => row.phase !== "approval").flatMap((row) => row.signers);
const done = (row) =>
  approved(row) &&
  (row.phase === "approval" ||
    (row.outcome === "fulfilled" &&
      row.signers.every((s) => s.result === "fulfilled") &&
      (!row.need || row.need === "Signed result" || row.note.trim())));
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
  value ? pill("good", "✓ Yes") : pill(waiting ? "neutral" : "wait", "No");
const sub = (text) => '<div class="sub clip">' + escape(text) + "</div>";
const closeBtn = '<button id="close" aria-label="Close">×</button>';
const search = '<input type="search" id="search" aria-label="Search" placeholder="Search">';
const status = (r) =>
  r.stopped
    ? "Stopped"
    : r.draft
      ? "In review"
      : r.post
        ? "Closed"
        : r.finished
          ? "Awaiting results"
          : r.demo
            ? "Simulation"
            : r.pre
              ? "Checks passed"
              : "Needs review";
let runs = [],
  active,
  filter = "all",
  token = "",
  busy = false,
  timer;
if (!preview) {
  token = location.hash.slice(1) || sessionStorage.getItem("asexec");
  history.replaceState(null, "", location.pathname);
  if (token) sessionStorage.setItem("asexec", token);
}
$("mode").textContent = preview ? "Interactive preview" : "Local workspace";
$("refresh").textContent = preview ? "↻  Reset preview" : "↻  Refresh";
function toast(msg) {
  $("toast").textContent = msg;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 4500);
}
async function api(edit) {
  const response = await fetch("/runs", {
    method: edit ? "POST" : "GET",
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    body: edit ? JSON.stringify(edit) : undefined,
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Open the private link printed by the dashboard.");
  return data;
}
async function refresh() {
  busy = true;
  $("refresh").disabled = true;
  main.innerHTML = '<div class="empty">Reading saved registers…</div>';
  try {
    runs = preview ? structuredClone(preview) : await api();
    openRun(active?.id);
  } catch (e) {
    runs = [];
    active = null;
    main.innerHTML = '<div class="empty">' + escape(e.message) + "</div>";
  } finally {
    busy = false;
    $("refresh").disabled = false;
  }
}
function openRun(id) {
  active = runs.find((r) => r.id === id);
  filter = "all";
  $("crumb").textContent = active?.title || "";
  $("crumb").className = "clip";
  main.className = active ? "" : "list";
  if (active) detail();
  else portfolio();
  window.scrollTo(0, 0);
}
$("home").onclick = () => {
  if (!busy) openRun();
};
$("refresh").onclick = refresh;
function bindTable(render, pick) {
  function update() {
    const items = render($("search").value.trim().toLowerCase());
    $("body").innerHTML =
      items.join("") || '<tr><td class="empty" colspan="9">No matching entries</td></tr>';
    $("body")
      .querySelectorAll("tr[data-id]")
      .forEach((tr) => {
        tr.onclick = () => pick(tr.dataset.id);
        tr.onkeydown = (e) => {
          if (["Enter", " "].includes(e.key)) {
            e.preventDefault();
            tr.click();
          }
        };
      });
  }
  $("search").oninput = update;
  update();
  return update;
}
function portfolio() {
  const items = [
    ["Experiments", runs.length, "#414bcc"],
    ["Pre-run complete", count(runs, (r) => r.pre), "#0b9568"],
    ["Needs pre-run review", count(runs, (r) => !r.pre), "#d68b22"],
    ["Post-run complete", count(runs, (r) => r.post), "#7857bd"],
  ];
  main.innerHTML = `
        <h1>Experiments</h1><p class="sub">Promise and evidence checks across runs. All times UTC.</p>
        <div class="stats">${items.map(([name, n, color]) => `<div class="stat"><div class="flex"><span class="dot" style="background:${color}"></span>${name}</div><strong>${n}</strong></div>`).join("")}</div>
        <div class="box"><div class="tools"><h2>All runs</h2><div class="actions">${search}
        <select id="scope" aria-label="Filter runs"><option value="all">All checks</option>
        <option value="review">Needs pre-run review</option><option value="open">Awaiting closeout</option>
        <option value="closed">Post-run complete</option></select></div></div>
        <div style="overflow:auto"><table class="portfolio"><colgroup>
        <col><col style="width:140px"><col style="width:115px"><col style="width:115px"><col style="width:140px"><col style="width:160px"><col style="width:36px">
        </colgroup><thead><tr><th>Experiment</th><th>Stage</th><th>Pre-run done</th><th>Post-run done</th>
        <th>Promises signed</th><th>Register read · UTC</th><th></th></tr></thead><tbody id="body"></tbody></table></div></div>
        <div class="caption">Pre-run checks cover every promise signature and all required pre-run evidence. Only a completed run can pass post-run checks. These checks do not authorize launch.</div>`;
  const update = bindTable(
    (q) =>
      runs
        .filter((r) => {
          const scope = $("scope").value;
          return (
            (r.title + " " + r.id + " " + status(r)).toLowerCase().includes(q) &&
            { all: true, review: !r.pre, open: r.finished && !r.post, closed: r.post }[scope]
          );
        })
        .map((r) => {
          const n = count(r.rows, approved);
          const initials = r.title
            .split(/\s+/)
            .slice(0, 2)
            .map((x) => x[0])
            .join("");
          return `<tr tabindex="0" data-id="${escape(r.id)}"><td><div class="flex"><div class="portrait">${escape(initials)}</div>
        <div class="clip"><div class="name">${escape(r.title)}</div>${sub("Register v" + r.version + " · " + r.rows.length + " promises" + (r.demo ? " · Doc snapshot" : " · " + (r.practice ? "Practice · " : "") + r.id.slice(0, 8)))}</div></div></td>
        <td>${pill(r.draft ? "wait" : r.demo ? "post" : r.post ? "good" : r.pre ? "before" : "wait", status(r))}</td>
        <td>${flag(r.pre)}</td><td>${flag(r.post, !r.finished)}</td>
        <td>${n} / ${r.rows.length}<div class="bar"><div style="width:${(100 * n) / (r.rows.length || 1)}%"></div></div></td>
        <td>${date(r.read)}${r.finished ? sub("End " + date(r.finished)) : ""}</td><td class="arrow">›</td></tr>`;
        }),
    openRun,
  );
  $("scope").onchange = update;
}
function outcome(row) {
  if (row.edited) return state("wait", "Needs review");
  if (row.phase === "approval")
    return approved(row) ? state("good", "Approved") : state("wait", "Pending");
  if (row.outcome === "simulated") return state("before", "Simulated");
  if (done(row)) return state("good", "Fulfilled");
  if (!row.outcome) return state(row.phase === "post" ? "neutral" : "wait", "Pending");
  return state("bad", row.outcome === "fulfilled" ? "Check signatures" : row.outcome);
}
function registerRow(row) {
  const names = row.signers.map((s) => s.name).join(", ");
  const total = row.signers.length,
    n = count(row.signers, (s) => s.status === "approved");
  const m = count(row.signers, (s) => !!s.result);
  const refused = row.signers.some((s) => s.status === "rejected");
  return `<tr tabindex="0" data-id="${escape(row.id)}">
        <td class="id">${escape(row.id)}</td>
        <td title="${escape(row.text)}">${row.edited ? '<span class="tag wait">Edited</span> ' : ""}${escape(row.summary || row.text)}</td>
        <td><span class="tag ${escape(row.phase)}">${phases[row.phase]}</span></td>
        <td title="${escape(names)}"><div class="owner">${state(refused ? "bad" : approved(row) ? "good" : "wait", refused ? "Declined" : n + "/" + total)}
        <span class="clip">${escape(names) || "Unassigned"}</span></div></td>
        <td>${outcome(row)}</td>
        <td>${
          row.phase === "approval"
            ? '<span class="muted">—</span>'
            : row.note
              ? '<span title="' + escape(row.note) + '">▤ &nbsp;View</span>'
              : '<span class="muted">Pending</span>'
        }</td>
        <td>${
          row.phase === "approval"
            ? '<span class="muted">Not required</span>'
            : state(
                total && m === total
                  ? row.outcome === "simulated"
                    ? "before"
                    : done(row)
                      ? "good"
                      : "bad"
                  : "wait",
                m + "/" + total + (row.outcome === "simulated" ? " demo" : " signed"),
              )
        }</td>
        <td class="arrow">›</td></tr>`;
}
function detail() {
  const r = active;
  const prior = r.rows.filter((p) => p.phase === "before");
  const gates = [
    [
      "Pre-run complete",
      r.pre,
      signed(r) +
        "/" +
        allSigners(r).length +
        " signatures · " +
        count(prior, done) +
        "/" +
        prior.length +
        " checks",
    ],
    [
      "Post-run complete",
      r.post,
      !r.finished ? "No completed run" : r.post ? "All results verified" : "Results outstanding",
    ],
  ];
  const match = {
    all: () => true,
    before: (p) => p.phase !== "post",
    post: (p) => p.phase === "post",
    missing: (p) => !done(p),
  };
  const link = /^[\w-]+$/.test(r.doc)
    ? `<a target="_blank" rel="noreferrer" href="https://docs.google.com/document/d/${r.doc}/edit">Google Doc ↗</a>`
    : "";
  main.innerHTML = `<div class="heading"><div class="title"><h1 class="clip" title="${escape(r.title)}">${escape(r.title)}</h1>
        ${sub("Register v" + r.version + " · " + (r.draft ? "Local draft · review and re-sign required" : r.notice))}</div>
        <div class="gates">${gates.map(([title, yes, info], i) => `<button class="gate" data-check="${i}"><div style="text-align:left"><b>${title}</b><small>${info}</small></div>${flag(yes, i && !r.finished)}</button>`).join("")}</div></div>
        <div class="box"><div class="tools"><div class="filters">${Object.entries({
          all: "All promises",
          before: "Pre-run",
          post: "Post-run",
          missing: "Open",
        })
          .map(
            ([k, v]) =>
              `<button data-filter="${k}" class="${k === "all" ? "active" : ""}">${v} <span>${count(r.rows, match[k])}</span></button>`,
          )
          .join("")}</div>
        <div class="actions">${search}<button id="history">◷ &nbsp;History</button>${link}</div></div>
        <div class="scroll"><table><colgroup><col style="width:55px"><col><col style="width:90px"><col style="width:21%"><col style="width:131px"><col style="width:91px"><col style="width:152px"><col style="width:32px"></colgroup>
        <thead><tr><th>ID</th><th>${r.demo ? "Promise summary" : "Promise"}</th><th>Due</th><th>Promise signatures</th><th>Fulfillment</th><th>Evidence</th><th>Fulfillment signatures</th><th></th></tr></thead>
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
            [p.id, p.text, p.summary, p.note, p.need, p.outcome, ...p.signers.map((s) => s.name)]
              .join(" ")
              .toLowerCase()
              .includes(q),
        )
        .map(registerRow),
    (id) => inspect(r.rows.find((p) => p.id === id)),
  );
  main.querySelectorAll("[data-filter]").forEach(
    (b) =>
      (b.onclick = () => {
        filter = b.dataset.filter;
        main
          .querySelectorAll("[data-filter]")
          .forEach((item) => item.classList.toggle("active", item === b));
        update();
      }),
  );
  main.querySelectorAll("[data-check], #checks").forEach((b) => (b.onclick = checks));
  $("changes").onclick = changes;
  $("history").onclick = timeline;
}
function panel(title, content, actions = "") {
  drawer.innerHTML = `<div class="panelhead"><h2 id="panelTitle">${escape(title)}</h2><span class="space"></span>${closeBtn}</div>
        <div class="panelbody">${content}</div>${actions ? '<div class="panelend">' + actions + "</div>" : ""}`;
  $("close").onclick = () => drawer.close();
  if (!drawer.open) drawer.showModal();
  $("close").focus();
}
drawer.onclick = (e) => {
  if (e.target === drawer && e.clientX < drawer.getBoundingClientRect().left) drawer.close();
};
function timeline() {
  const r = active;
  const events = [...(r.events || [])].reverse();
  panel(
    "History",
    `<section><h3>${escape(r.title)} · UTC</h3><p class="sub">${escape(r.notice)}</p></section>
        <section class="timeline">${events.map((e) => `<div class="event"><time>${date(e.at)}</time><p>${escape(e.message)}</p></div>`).join("") || "No recorded events"}</section>`,
    '<button id="seeChanges">Edited &amp; deleted</button>',
  );
  $("seeChanges").onclick = changes;
}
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
    '<button id="seeHistory">Full history</button>',
  );
  $("seeHistory").onclick = timeline;
}
function checks() {
  const r = active;
  const before = r.rows.filter((row) => row.phase === "before"),
    after = r.rows.filter((row) => row.phase === "post");
  const n = needed(r);
  panel(
    "Check details",
    `<section><h3>Pre-run complete</h3>${flag(r.pre)}
        <p>All promise signatures and all required pre-run results, evidence and fulfillment signatures must be present.</p>
        <p>${signed(r)} of ${allSigners(r).length} promise signatures<br>${count(before, done)} of ${before.length} pre-run results fulfilled</p></section>
        <section><h3>Post-run complete</h3>${flag(r.post)}
        <p>A completed run and verified fulfillment of every duty are required. Simulated outcomes do not count.</p>
        <p>${count(after, done)} of ${after.length} post-run results fulfilled<br>${count(n, (s) => s.result)} of ${n.length} fulfillment signatures${r.demo ? " shown in the demo" : ""}</p></section>
        <section><h3>Run details · UTC</h3><p>Register read &nbsp; ${date(r.read)}<br>Checked &nbsp; ${date(r.checked)}<br>Started &nbsp; ${date(r.started)}<br>Finished &nbsp; ${date(r.finished)}</p>
        <p class="sub">${escape(r.notice)}</p>
        <div class="alert">These checks do not authorize launch. ${r.demo ? "The document shows example signatures only." : "Use AsExec verification before acting."}</div>
        ${r.post_issue ? "<p>" + escape(r.post_issue) + "</p>" : ""}
        ${r.blockers.map((msg) => "<p>" + escape(msg) + "</p>").join("")}</section>`,
  );
}
function signatures(row) {
  return (
    row.signers
      .map(
        (s) => `<div class="signer"><b>${escape(s.name)}</b>
        <div class="flex">${state(s.status === "approved" ? "good" : "wait", s.status === "approved" ? "Promise signed" : s.status === "stale" ? "New signature required" : s.status)}
        <small>${s.at ? date(s.at) + " UTC" : ""}</small></div>
        ${row.phase === "approval" ? "" : `<div class="flex">${state(row.outcome === "simulated" ? "before" : s.result === "fulfilled" ? "good" : s.result ? "bad" : "wait", s.result ? (row.outcome === "simulated" ? "Demo signature · " : "Fulfillment signed · ") + s.result : "Fulfillment pending")}<small>${s.resultAt ? date(s.resultAt) + " UTC" : ""}</small></div>`}</div>`,
      )
      .join("") || "No signers assigned"
  );
}
function inspect(row) {
  const buttons = active.editable
    ? '<button class="danger" id="remove">Delete promise</button><div class="space"></div><button class="primary" id="edit">Edit promise</button>'
    : "Frozen run · read-only";
  panel(
    "Promise " + row.id,
    `<section><span class="tag ${escape(row.phase)}">${phases[row.phase]}</span>
        <h2>${escape(row.text)}</h2>${outcome(row)}</section><section><h3>Signatures</h3>${signatures(row)}
        ${row.phase === "approval" ? sub("No separate fulfillment signature required.") : ""}</section>
        ${
          row.phase !== "approval"
            ? `<section><h3>Evidence required</h3><p>${escape(row.need || "Signed result")}</p></section>
        <section><h3>Fulfillment &amp; evidence</h3><p>${escape(row.note || "No evidence recorded yet.")}</p></section>`
            : ""
        }
        <section class="sub">${escape(active.notice)}</section>`,
    buttons,
  );
  if (active.editable) {
    $("remove").onclick = () => edit(row, true);
    $("edit").onclick = () => edit(row, false);
  }
}
function edit(row, remove) {
  const action = remove ? "Delete" : "Edit";
  panel(
    action + " " + row.id,
    `<section>${
      remove
        ? "<p>" + escape(row.text) + "</p>"
        : '<label class="label" for="new">Promise</label><textarea id="new" maxlength="3000" rows="5">' +
          escape(row.text) +
          "</textarea>"
    }
        <br><label class="label" for="reason">Reason for change</label><textarea id="reason" rows="3" maxlength="500" required></textarea></section>
        <div class="alert">Both checks will turn to No. Previous wording and signatures stay in history. Review the revised plan and request fresh signatures.
        ${remove ? "Deleting a row does not retire a duty required by the plan." : ""}</div>
        <p>${preview ? "Preview changes last until reset or reload." : "Saved as a local draft. The Google Doc and signed records stay unchanged."}</p>
        <p role="alert" id="error" style="color:var(--red)"></p>`,
    '<button id="back">Cancel</button><span class="space"></span><button id="save" class="' +
      (remove ? "danger" : "primary") +
      '">' +
      (remove ? "Confirm deletion" : "Save revision") +
      "</button>",
  );
  $("back").onclick = () => inspect(row);
  $("save").onclick = async () => {
    const reason = $("reason").value.trim(),
      text = remove ? null : $("new").value.trim();
    if (!reason || (!remove && (!text || text === row.text || /[\n\r|]/.test(text)))) {
      $("error").textContent =
        "Add a reason and, for an edit, a changed promise on one line without a pipe.";
      return;
    }
    const r = active;
    $("save").disabled = true;
    try {
      if (preview) {
        const at = new Date().toISOString();
        r.history.push({
          id: row.id,
          text: row.text,
          new: text,
          owners: row.signers.map((s) => s.name).join(", "),
          original: structuredClone(row),
          reason,
          at,
        });
        r.events.push({
          at,
          message: (remove ? "Deleted " : "Edited ") + row.id + " in preview. " + reason,
        });
        if (remove) r.rows = r.rows.filter((p) => p !== row);
        else
          Object.assign(row, {
            text,
            summary: "",
            edited: true,
            note: "",
            outcome: "",
            signers: row.signers.map((s) => ({ name: s.name, status: "stale", result: "" })),
          });
        Object.assign(r, {
          pre: false,
          post: false,
          draft: true,
          blockers: ["Review the revised register and re-sign."],
        });
      } else {
        const updated = await api({ run: r.id, id: row.id, revision: r.revision, new: text, reason });
        runs[runs.indexOf(r)] = updated;
      }
      drawer.close();
      openRun(r.id);
      toast("Change recorded in Edited & deleted");
    } catch (e) {
      $("error").textContent = e.message;
      $("save").disabled = false;
    }
  };
}
refresh();

// Review notes live only in the self-contained preview. Nothing is sent to a server.
if (preview) {
  const notes = [];
  const feedback = document.createElement("button");
  feedback.textContent = "Comment";
  feedback.className = "primary";
  $("refresh").before(feedback);
  function comment() {
    const location = active ? active.title : "Experiments";
    panel(
      "Preview comments",
      `<section><h3>${escape(location)}</h3>
            <label class="label" for="commentText">What would you change?</label>
            <textarea id="commentText" rows="4" placeholder="Mention a promise ID or part of the screen"></textarea>
            <button class="primary" id="addNote">Add comment</button>
            <p class="sub">Comments stay in this tab until reload. Copy them into the chat to share feedback.</p></section>
            <section><h3>All comments</h3><textarea readonly id="feedback" rows="8"></textarea>
            <button id="copy">Copy comments</button></section>`,
    );
    $("feedback").value = notes.join("\n\n");
    $("addNote").onclick = () => {
      if (!$("commentText").value.trim()) return;
      notes.push(location + " — " + $("commentText").value.trim());
      feedback.textContent = "Comments (" + notes.length + ")";
      $("feedback").value = notes.join("\n\n");
      $("commentText").value = "";
    };
    $("copy").onclick = async () => {
      $("feedback").select();
      try {
        await navigator.clipboard.writeText($("feedback").value);
        $("copy").textContent = "Copied";
      } catch {
        $("copy").textContent = "Selected · press Ctrl/Cmd+C";
      }
    };
  }
  feedback.onclick = comment;
}
