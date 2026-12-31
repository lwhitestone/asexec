// Browser adapter for the same board transactions used by the command line.
let demoPeople = samplePeople,
  keyEvents = [];
let boardRevision = -1,
  demoKit;
async function loadBoard() {
  const data = await api(null, "/board");
  runs = data.runs;
  directoryUsers = data.people;
  demoPeople = data.demoPeople || samplePeople;
  keyEvents = data.directoryHistory || [];
  boardRevision = data.revision;
}
async function sendBoard(action) {
  let response = await api(action, "/board");
  if (response.job) {
    for (let attempt = 0; attempt < 1500; attempt++) {
      await new Promise((resolve) => setTimeout(resolve, 1300));
      const job = await api(null, "/job?id=" + response.job);
      if (job.error) throw Error(job.error);
      if (job.done) return job;
    }
    throw Error("Still queued. Refresh before retrying.");
  }
  return response;
}
async function submitKey(data) {
  const stop = agentProgress({ kind: data.kind || "upload" });
  try {
    await sendBoard({ kind: "upload", ...data });
    await loadBoard();
    return directoryUsers;
  } finally {
    stop();
  }
}
function fail(error) {
  if (drawer.open && $("error")) $("error").textContent = error.message;
  else toast(error.message);
}
function agentProgress(action) {
  const message =
    {
      document: "Adding the Google Doc",
      extract: "Reading the plan and reviewing promises",
      request:
        action.phase === "promise"
          ? "Saving accepted promises to Google Docs"
          : "Checking the source and preparing requests",
      decide: "Verifying signatures against the assigned keys",
      result: "Saving evidence",
      simulate: "Preparing simulated evidence",
      verifyPre: "Verifying pre-run checks",
      beginPost: active?.demo ? "Checking simulation prerequisites" : "Recording the completed run",
      verifyPost: "Checking post-run evidence",
      upload: "Checking the public key",
      editPerson: "Updating this person",
      removeKey: "Revoking the key",
      replaceKey: "Checking the new key",
      deletePerson: "Removing this person",
    }[action.kind] || "Updating the register";
  const status = document.createElement("div");
  status.className = "agent-progress";
  status.setAttribute("role", "status");
  status.innerHTML = "<i></i><span>" + message + '…</span><small aria-hidden="true">0s</small>';
  const start = Date.now();
  const timer = setInterval(() => {
    status.querySelector("small").textContent = Math.floor((Date.now() - start) / 1000) + "s";
  }, 1000);
  const controls = [...drawer.querySelectorAll("input,select,textarea,button")].filter(
    (x) => !x.disabled,
  );
  controls.forEach((x) => (x.disabled = true));
  const prevent = (e) => e.preventDefault();
  drawer.addEventListener("cancel", prevent);
  drawer.setAttribute("aria-busy", "true");
  drawer.querySelector(".panelhead").after(status);
  return () => {
    drawer.removeEventListener("cancel", prevent);
    drawer.removeAttribute("aria-busy");
    clearInterval(timer);
    status.remove();
    controls.forEach((x) => (x.disabled = false));
  };
}
function completeAction(action) {
  const r = active;
  const n = action.decisions?.length;
  const label = r.sourceChanged
    ? "Source changed · review required"
    : {
        document: "Plan added · ready to extract",
        extract: r.rows.length + " promises extracted · ready for review",
        request:
          action.phase === "promise" && r.publication
            ? "Requests created · saved to " + r.publication.mode
            : "Signature requests created",
        decide: n + (n === 1 ? " signature verified" : " signatures verified"),
        result: "Evidence saved · ready for review",
        simulate: "Simulated evidence prepared",
        verifyPre: r.pre ? "Pre-run checks passed · launch blocked" : "Pre-run review incomplete",
        beginPost: r.demo ? "Simulation started · no experiment ran" : "Run recorded",
        verifyPost: r.simulationComplete
          ? "Simulation verified · no experiment ran"
          : r.post
            ? "Post-run checks passed"
            : "Post-run review incomplete",
      }[action.kind] || "Saved to history";
  if (drawer.open) {
    const status = document.createElement("div");
    status.className = "agent-complete";
    status.setAttribute("role", "status");
    status.textContent = label;
    drawer.querySelector(".panelhead").after(status);
  } else toast(label);
}
async function dispatch(action) {
  if (busy) return;
  busy = true;
  if ($("error")) $("error").textContent = "";
  const stop = agentProgress(action);
  let saved = false;
  try {
    const { run } = await sendBoard(
      action.kind === "document"
        ? action
        : { ...action, run: active.id, revision: active.revision },
    );
    await loadBoard();
    drawer.close();
    openRun(run);
    saved = true;
    if (active.sourceChanged || action.kind.startsWith("verify")) return checks();
    if (action.kind === "extract") return reviewBatch("promise");
    if (action.kind === "beginPost" || action.kind === "simulate")
      return reviewBatch(action.phase || "post");
    if (action.kind === "request")
      return decisions(
        action.phase === "promise" ? "promise" : "evidence",
        active.rows.filter((p) => action.phase === "promise" || p.phase === action.phase),
      );
    const p =
      action.kind === "add" ? active.rows.at(-1) : active.rows.find((x) => x.id === action.id);
    if (p) {
      markSelection(active.rows.indexOf(p), true);
      inspect(p);
    }
  } catch (e) {
    fail(e);
  } finally {
    stop();
    busy = false;
    if (saved) completeAction(action);
  }
}
function addDocument() {
  panel(
    "Add plan",
    input("docName", "Experiment name") +
      input("docURL", "Google Docs link · single-tab plan") +
      options("environment", "Register", [
        ["team", "Team · approved public keys"],
        ["demo", "Demo · fictional signers and simulated evidence"],
      ]) +
      "<p>Step 1 sends the plan to Codex. When you accept the promises, the agent adds them to this Doc. If you only have view access, it creates a private copy instead.</p>" +
      errors(),
    button("cancel", "Cancel") + button("save", "Add plan", "primary"),
  );
  $("cancel").onclick = () => drawer.close();
  $("save").onclick = () =>
    dispatch({
      kind: "document",
      url: $("docURL").value,
      title: $("docName").value,
      demo: $("environment").value === "demo",
    });
  choices(
    "docName",
    runs.map((r) => r.title),
  );
  choices(
    "docURL",
    runs.filter((r) => r.doc).map((r) => "https://docs.google.com/document/d/" + r.doc + "/edit"),
  );
  $("docName").focus();
}
function managedPromise(p) {
  form(
    p,
    p ? "Edit " + p.id : "Add promise",
    area("text", "Promise", p?.text) +
      options("phase", "Due", Object.entries(phases), p?.phase || "before") +
      input(
        "names",
        "Required signers, separated by commas",
        p?.signers.map((s) => s.name).join(", "),
      ) +
      "<small>Type a name or title. Use Enter to select and a comma to add another signer.</small>" +
      '<div id="requirement">' +
      input("need", "Evidence required", p?.need) +
      "</div>" +
      input("clauses", "Source labels · search by label or passage", p?.clauses?.join(" ")) +
      (p ? area("reason", "Why is it changing?") : "") +
      "<p>Changing the register requires fresh signatures and evidence for the new version. Previous records remain in History.</p>",
    p ? "Save revision" : "Add promise",
    () => ({
      kind: p ? "edit" : "add",
      text: $("text").value,
      phase: $("phase").value,
      names: $("names").value.replace(/,\s*$/, ""),
      need: $("need").value,
      clauses: $("clauses").value,
      reason: $("reason")?.value,
    }),
  );
  formSuggestions();
  $("phase").onchange = () => {
    $("requirement").hidden = $("phase").value === "approval";
  };
  $("phase").onchange();
}
const workflow = [
  ["Plan", "View the linked plan or add a new experiment."],
  ["Extract", "Ask Codex to identify promises, timing, signers and evidence."],
  ["Request", "Review the register and request all promise signatures."],
  ["Sign promises", "Approve or decline individual promises as the assigned signer."],
  ["Pre-run evidence", "Record outcomes and evidence before the run, then request signatures."],
  ["Sign pre-run", "Sign or decline pre-run evidence."],
  ["Check readiness", "Recheck the source and verify signatures. Never launches a run."],
  ["Post-run evidence", "Record a completed external run or a simulation and collect evidence."],
  ["Sign post-run", "Sign or decline post-run evidence."],
  ["Verify", "Verify the post-run evidence and report completion."],
];
const errors = () => '<div id="error" role="status" class="alert"></div>';
function workflowBar(r) {
  const next = !r.plan
    ? 1
    : !r.promisesSigned
      ? r.rows.some((p) => p.request?.type === "promise")
        ? 3
        : 2
      : !r.pre
        ? r.rows.some((p) => p.phase === "before" && p.request)
          ? 5
          : 4
        : !r.readyCheck
          ? 6
          : !r.runRecord
            ? 7
            : r.rows.some((p) => p.phase === "post" && p.request)
              ? 8
              : r.rows.some((p) => p.phase === "post" && !done(p))
                ? 7
                : 9;
  return (
    '<nav class="workflow" aria-label="Experiment workflow">' +
    workflow
      .map(
        ([title, help], i) =>
          `<button class="${next === i ? "next" : ""}" title="${help}" data-step="${i}" aria-keyshortcuts="${i}">${i ? "<b>" + i + "</b> " : ""}${title}</button>`,
      )
      .join("") +
    "</nav>"
  );
}
function workflowStep(i) {
  const r = active,
    phase = i < 6 ? "before" : "post";
  if (i === 0) {
    panel(
      "Plan",
      `<section><h2>${escape(r.title)}</h2><a href="https://docs.google.com/document/d/${escape(r.doc)}/edit" rel="noreferrer" target="_blank">Open source plan ↗</a>${r.publication ? "<p>Accepted promises · v" + r.publishedVersion + " · " + r.publication.mode + "</p>" + (r.publication.mode === "private copy" ? '<a target="_blank" rel="noreferrer" href="https://docs.google.com/document/d/' + escape(r.publication.document) + '/edit">Open working copy ↗</a>' : "") : ""}${r.plan ? jsonBlock("Plan SHA-256", r.plan) : ""}</section>`,
      button("newDoc", "Add plan"),
    );
    $("newDoc").onclick = addDocument;
    return;
  }
  if (i === 1 || !r.plan) {
    if (r.plan) return reviewBatch("promise");
    panel(
      "1 · Extract promises",
      "<p>Read the plan, propose one duty per deadline and flag unclear assignments. Review before requesting signatures.</p>" +
        errors(),
      button("extract", "Extract promises", "primary"),
    );
    $("extract").onclick = () => dispatch({ kind: "extract" });
    return;
  }
  if (i === 2) return reviewBatch("promise");
  if (i === 3) return decisions("promise", r.rows);
  if (i === 5 || i === 8)
    return decisions(
      "evidence",
      r.rows.filter((p) => p.phase === phase),
    );
  if (i === 4 || i === 7) {
    if (!r.promisesSigned || (i === 7 && !r.readyCheck && !r.runRecord)) {
      panel(
        "Complete earlier steps",
        "<p>" +
          (!r.promisesSigned
            ? "Sign all promises and resolve pending deletions first."
            : "Complete pre-run checks and use Step 6 to verify readiness first.") +
          "</p>",
        button("goChecks", "Check details"),
      );
      $("goChecks").onclick = checks;
      return;
    }
    if (i === 7 && !r.runRecord) {
      panel(
        "7 · Post-run evidence",
        "<p>First verify readiness. Recording the run freezes the promises and pre-run evidence.</p>" +
          (r.demo
            ? "<p>Simulation only. No experiment will run. Real post-run completion stays false.</p>"
            : area("reference", "Completed external run · run ID and report reference") +
              '<label for="finished">Actual finish time · UTC</label><input type="datetime-local" step="0.001" id="finished">' +
              button("finishNow", "Use current time")) +
          errors(),
        button("beginPost", r.demo ? "Start simulation" : "Record completed run", "primary"),
      );
      if ($("finishNow"))
        $("finishNow").onclick = () => {
          $("finished").value = new Date().toISOString().slice(0, -1);
        };
      $("beginPost").onclick = () =>
        dispatch({
          kind: "beginPost",
          reference: $("reference")?.value,
          finished: $("finished")?.value ? $("finished").value + "Z" : undefined,
        });
      return;
    }
    return reviewBatch(phase);
  }
  panel(
    i + " · " + workflow[i][0],
    "<p>" +
      workflow[i][1] +
      "</p>" +
      r.blockers.map((x) => "<p>" + escape(x) + "</p>").join("") +
      errors(),
    button("verify", i === 6 ? "Verify readiness" : "Verify completion", "primary"),
  );
  $("verify").onclick = () => dispatch({ kind: i === 6 ? "verifyPre" : "verifyPost" });
}
function reviewBatch(phase) {
  const promise = phase === "promise",
    rows = active.rows.filter((p) => promise || p.phase === phase);
  const gaps = promise ? 0 : rows.filter((p) => !p.note).length;
  const notes = promise ? [active.agentSummary, ...active.review].filter(Boolean) : [];
  const pending = rows.some((p) => p.request?.type === (promise ? "promise" : "evidence"));
  const due = rows.some(
    (p) =>
      !p.deletion &&
      (promise
        ? !approved(p) && (!p.promiseRequest || p.signers.some((s) => s.status === "rejected"))
        : !p.evidenceRequest || p.signers.some((s) => s.resultAt && !s.result)),
  );
  const editable = promise
    ? active.editable
    : phase === "before"
      ? active.editable && active.promisesSigned
      : active.canReport;
  panel(
    promise ? "Review promises" : phases[phase] + " evidence",
    "<section><h3>" +
      rows.length +
      (promise ? " promises" : " checks · " + gaps + " missing") +
      "</h3>" +
      (promise && active.agentReview
        ? sub("Agent review · " + active.agentReview.passes + " passes · last three unchanged")
        : "") +
      notes.map((x) => "<p>" + escape(x) + "</p>").join("") +
      "<p>Review each item and the assigned signers before accepting.</p></section>" +
      (promise && due && editable && active.publishedVersion !== active.version
        ? "<p>Accepting appends this register version to the source Doc or a private copy if view-only. Anyone with access to that Doc can read the promises and signer names.</p>"
        : "") +
      rows
        .map(
          (p) => `<section><h3>${p.id} · ${phases[p.phase]}</h3><p>${escape(p.text)}</p>
 ${sourceText(p)}
 <p class="sub">${escape(p.signers.map((s) => personLabel(s.name, p)).join(", "))}</p>
 ${p.phase === "approval" ? "" : "<p>Required · " + escape(p.need) + "</p>"}
 ${promise ? "" : "<p>" + escape(p.note ? p.outcome + " · " + p.note : "Missing") + "</p>"}
 <button data-open="${p.id}">${promise || !editable ? "Review" : "Record evidence"}</button></section>`,
        )
        .join("") +
      errors(),
    (active.demo && gaps && editable ? button("fill", "Fill simulated evidence") : "") +
      (rows.length && !gaps && editable && due
        ? button("requestBatch", "Accept & request signatures", "primary")
        : pending
          ? button("openSigning", "Review pending signatures", "primary")
          : ""),
  );
  if ($("openSigning"))
    $("openSigning").onclick = () => decisions(promise ? "promise" : "evidence", rows);
  drawer.querySelectorAll("[data-open]").forEach(
    (b) =>
      (b.onclick = () => {
        const p = rows.find((p) => p.id === b.dataset.open);
        if (promise || !editable) inspect(p);
        else resultForm(p);
      }),
  );
  if ($("fill")) $("fill").onclick = () => dispatch({ kind: "simulate", phase });
  if ($("requestBatch"))
    $("requestBatch").onclick = () => dispatch({ kind: "request", phase, accept: true });
}
function exportJson(name, data, extension = ".json") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = name + extension;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
const binaryHex = (hex) => Uint8Array.from(hex.match(/../g), (b) => parseInt(b, 16));
async function demoSign(item, decision) {
  const payload = item.payload,
    person = Object.values(demoKit.keys).find(
      (k) => k.public_key === demoPeople.find((p) => p.name === item.name)?.public_key,
    );
  if (!person || !/^[a-f0-9]{64}$/.test(person.private_key))
    throw Error("Load the matching demo kit.");
  const key = await crypto.subtle.importKey(
    "pkcs8",
    binaryHex("302e020100300506032b657004220420" + person.private_key),
    "Ed25519",
    false,
    ["sign"],
  );
  const signedAt = new Date().toISOString();
  const sig = await crypto.subtle.sign(
    "Ed25519",
    key,
    new TextEncoder().encode(payload + "\n" + decision + "\n" + signedAt),
  );
  return {
    signedAt,
    id: item.id,
    name: item.name,
    kind: item.kind,
    decision,
    signature: Array.from(new Uint8Array(sig), (x) => x.toString(16).padStart(2, "0")).join(""),
  };
}
function decisions(kind, rows) {
  const items = rows.flatMap((p) =>
    p.signers
      .filter((s) => s.packets[kind])
      .map((s) => ({ id: p.id, name: s.name, kind, payload: s.packets[kind] })),
  );
  const demo = active.demo;
  if (!items.length) {
    panel(
      "Signature requests",
      "<p>No pending decisions with an approved key. Review the requests and any missing keys or declines.</p>",
      button("goChecks", "Check details"),
    );
    $("goChecks").onclick = checks;
    return;
  }
  panel(
    kind === "delete" ? "Review deletion" : kind === "promise" ? "Sign promises" : "Sign evidence",
    "<p>" +
      escape(active.title) +
      " · v" +
      active.version +
      "</p>" +
      (demo
        ? '<label for="kit">Demo signing kit · this tab only</label><input id="kit" type="file" accept=".json"><p id="loaded">' +
          (demoKit ? "Demo keys loaded" : "Choose asexec-demo-keys.json") +
          "</p>"
        : '<p>Download a request, review and sign it locally with your AsExec key, then choose the signed decision file. Keep the private key offline.</p><code>python -m examples.dashboard.sign request.json --key my-key --out decision.json</code><label for="receipt">Signed decision files</label><input id="receipt" type="file" multiple accept=".json">') +
      items
        .map((item, i) => {
          const d = JSON.parse(item.payload);
          return `<section><h3>${item.id} · ${escape(item.name)} · ${escape(d.titleOfSigner)}</h3><p>${escape(d.promise.text)}</p>
   ${sourceText(d.promise)}
   <p>${phases[d.promise.phase]} · ${escape(d.promise.need)}</p>
   ${kind === "delete" ? "<strong>Remove this promise?</strong><p>" + escape(d.request.reason) + "</p>" : ""}
   ${kind === "evidence" ? "<p>" + escape(d.outcome + " · " + d.note) + "</p>" + (d.runRecord ? "<p>" + escape(d.runRecord.reference) + "</p>" : "") : ""}
   ${jsonBlock("Exact request", d)}
   ${
     demo
       ? options("choice" + i, "Decision", [
           ["", "Skip"],
           ["approve", "Approve"],
           ["decline", "Decline"],
         ])
       : '<button data-download="' + i + '">Download request</button>'
   }</section>`;
        })
        .join("") +
      errors(),
    (demo && items.length > 1 ? button("selectAll", "Select all approvals") : "") +
      button("submitDecisions", demo ? "Sign selected" : "Verify & submit", "primary"),
  );
  if (demo) {
    $("kit").onchange = async () => {
      demoKit = null;
      try {
        const data = JSON.parse(await $("kit").files[0].text());
        if (
          data.demoOnly !== true ||
          !items.every((item) =>
            Object.values(data.keys).some(
              (k) => k.public_key === demoPeople.find((p) => p.name === item.name)?.public_key,
            ),
          )
        )
          throw Error();
        demoKit = data;
        $("loaded").textContent = "Demo keys loaded";
      } catch {
        $("loaded").textContent = "Choose the matching demo kit.";
      }
    };
    if ($("selectAll"))
      $("selectAll").onclick = () =>
        items.forEach((_, i) => {
          if (!$("choice" + i).value) $("choice" + i).value = "approve";
        });
  } else
    drawer
      .querySelectorAll("[data-download]")
      .forEach(
        (b) =>
          (b.onclick = () => exportJson("request", { payload: items[b.dataset.download].payload })),
      );
  $("submitDecisions").onclick = async () => {
    try {
      let decisions = [];
      if (demo) {
        if (!demoKit) throw Error("Choose the demo kit first.");
        for (const [i, item] of items.entries()) {
          const choice = $("choice" + i).value;
          if (choice) decisions.push(await demoSign(item, choice));
        }
      } else {
        for (const file of $("receipt").files) {
          const { name, id, decision, kind, signature, signedAt } = JSON.parse(await file.text());
          if (
            !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}(?:Z|\+00:00)$/.test(signedAt) ||
            !items.some((x) => x.name === name && x.id === id && x.kind === kind) ||
            !/^([0-9a-f]{128})$/.test(signature) ||
            !["approve", "decline"].includes(decision)
          )
            throw Error("Choose only signed decisions for these requests.");
          decisions.push({ name, id, decision, kind, signature, signedAt });
        }
      }
      if (!decisions.length) throw Error("Choose at least one decision.");
      await dispatch({ kind: "decide", decisions });
    } catch (e) {
      fail(e);
    }
  };
}
if (managed)
  setInterval(async () => {
    if (busy || drawer.open || document.hidden) return;
    try {
      const data = await api(null, "/status");
      $("mode").textContent = data.offline
        ? "Agent offline · saved view"
        : hosted
          ? "Private workspace"
          : "Local workspace";
      syncState(!data.offline);
      if (
        (data.revision !== boardRevision || !main.querySelector("table")) &&
        !busy &&
        !drawer.open
      ) {
        const search = $("search")?.value,
          previous = filter,
          scope = $("scope")?.value;
        if (document.activeElement?.matches("input,select")) return;
        await refresh();
        if (active) main.querySelector('[data-filter="' + previous + '"]')?.click();
        if (scope && $("scope")) $("scope").value = scope;
        if ((search || scope) && $("search")) {
          $("search").value = search;
          $("search").dispatchEvent(new Event("input"));
        }
      }
    } catch {
      syncState(false);
      $("mode").textContent = "Disconnected · saved view";
    }
  }, 3000);

// Known values are suggestions only. New facts and decisions always require human input.
function choices(id, values) {
  const field = $(id);
  if (!field || field.list) return;
  const list = document.createElement("datalist");
  list.id = id + "-options";
  for (const value of new Set(values.filter(Boolean))) {
    const option = document.createElement("option");
    option.value = value;
    list.append(option);
  }
  field.setAttribute("list", list.id);
  field.after(list);
}
function sourceText(p, expanded = false) {
  if (!p.clauses?.length) return "";
  const passages = p.clauses
    .map((key) => {
      const value = Object.hasOwn(active.sources || {}, key)
        ? active.sources[key]
        : "Passage unavailable for this label.";
      return (
        '<div class="passage"><b>' +
        escape(key) +
        "</b><blockquote>" +
        escape(value) +
        "</blockquote></div>"
      );
    })
    .join("");
  return (
    '<details class="source" ' +
    (expanded ? "open" : "") +
    "><summary>Source · " +
    escape(p.clauses.join(", ")) +
    "</summary>" +
    passages +
    "</details>"
  );
}
function tokens(id, items, delimiter) {
  const field = $(id);
  if (!field) return;
  const menu = document.createElement("div");
  menu.className = "suggestions";
  menu.id = id + "-list";
  menu.hidden = true;
  menu.setAttribute("role", "listbox");
  field.after(menu);
  field.setAttribute("role", "combobox");
  field.autocomplete = "off";
  field.setAttribute("aria-autocomplete", "list");
  field.setAttribute("aria-controls", menu.id);
  let selected, matches, start, end;
  function hide() {
    menu.hidden = true;
    field.setAttribute("aria-expanded", "false");
    field.removeAttribute("aria-activedescendant");
  }
  function accept(i) {
    const before = field.value.slice(0, start),
      after = field.value.slice(end);
    const prefix = before + (delimiter === "," && before ? " " : "") + matches[i][0];
    field.value = prefix + after;
    field.setSelectionRange(prefix.length, prefix.length);
    field.dispatchEvent(new Event("input", { bubbles: true }));
    hide();
  }
  function highlight(i) {
    selected = i;
    [...menu.children].forEach((el, n) => el.setAttribute("aria-selected", String(i === n)));
    const el = menu.children[i];
    field.setAttribute("aria-activedescendant", el.id);
    if (el.offsetTop < menu.scrollTop) menu.scrollTop = el.offsetTop;
    else if (el.offsetTop + el.offsetHeight > menu.scrollTop + menu.clientHeight)
      menu.scrollTop = el.offsetTop + el.offsetHeight - menu.clientHeight;
  }
  function draw() {
    const value = field.value,
      pos = field.selectionStart;
    const clean = delimiter === "," ? value : value.replace(/,/g, " ");
    start = clean.lastIndexOf(delimiter, pos - 1) + 1;
    end = clean.indexOf(delimiter, pos);
    if (end < 0) end = value.length;
    const q = value.slice(start, end).trim().toLowerCase();
    const used = clean
      .toLowerCase()
      .split(delimiter)
      .map((x) => x.trim());
    // A complete value must not turn into a longer partial match on Tab.
    if (q && items.some(([v]) => v.toLowerCase() === q)) return hide();
    matches = items
      .filter(
        ([v, label]) =>
          !used.includes(v.toLowerCase()) && (v + " " + label).toLowerCase().includes(q),
      )
      .sort(
        (a, b) =>
          Number(b[0].toLowerCase().startsWith(q)) - Number(a[0].toLowerCase().startsWith(q)),
      )
      .slice(0, 30);
    if (!matches.length) return hide();
    menu.replaceChildren();
    matches.forEach(([v, label], i) => {
      const el = document.createElement("div");
      el.id = id + "-option-" + i;
      el.setAttribute("role", "option");
      el.innerHTML = "<b>" + escape(v) + "</b><small>" + escape(label) + "</small>";
      el.onmousedown = (e) => e.preventDefault();
      el.onclick = () => accept(i);
      menu.append(el);
    });
    menu.hidden = false;
    field.setAttribute("aria-expanded", "true");
    highlight(0);
    const body = field.closest(".panelbody");
    const overflow = menu.getBoundingClientRect().bottom - body.getBoundingClientRect().bottom;
    if (overflow > 0) body.scrollTop += overflow + 6;
  }
  hide();
  for (const event of ["focus", "input", "click"]) field.addEventListener(event, draw);
  field.addEventListener("blur", hide);
  field.addEventListener("keydown", (e) => {
    if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
    if (menu.hidden) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        draw();
      }
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      hide();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      highlight((selected + (e.key === "ArrowUp" ? -1 : 1) + matches.length) % matches.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      accept(selected);
    } else if (
      e.key === "," &&
      delimiter === "," &&
      field.value.slice(start, end).trim() &&
      end === field.value.length
    ) {
      e.preventDefault();
      accept(selected);
      field.value += ", ";
      draw();
    } else if (["Home", "End", "ArrowLeft", "ArrowRight"].includes(e.key)) hide();
  });
}
function formSuggestions() {
  const people = active.demo
    ? demoPeople.filter((x) => x.status !== "Revoked")
    : directoryUsers.filter((x) => x.status === "Approved");
  tokens(
    "names",
    people.map((p) => [p.name, p.title]),
    ",",
  );
  tokens(
    "clauses",
    Object.entries(active.sources || {}).sort(([a], [b]) =>
      a.localeCompare(b, undefined, { numeric: true }),
    ),
    " ",
  );
  choices(
    "need",
    active.rows.filter((p) => p.phase !== "approval").map((p) => p.need),
  );
  if ($("clauses")) {
    const preview = document.createElement("div");
    $("clauses-list").after(preview);
    const show = () =>
      (preview.innerHTML = sourceText(
        {
          clauses: $("clauses")
            .value.split(/[\s,]+/)
            .filter(Boolean),
        },
        true,
      ));
    $("clauses").addEventListener("input", show);
    show();
  }
}
