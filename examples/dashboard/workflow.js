// Browser adapter for the same board transactions used by the command line.
let demoPeople = samplePeople,
  keyEvents = [];
let boardRevision = -1;
const fakePerson = (name) => demoPeople.find((p) => p.name === name);
const visibleName = (name) =>
  demoPeople.find((p) => p.originalName === name || p.numberedName === name)?.name || name;
// Keep an untouched export, including every byte of each signed request.
const originalRegisters = new WeakMap();
function displayText(value, r = active) {
  const names = r?.displayAliases;
  if (!value || !names || !Object.keys(names).length) return value;
  const words = Object.keys(names)
    .sort((a, b) => b.length - a.length)
    .map((n) => n.replace(/[.*+?^$\x7b\x7d()|[\]\\]/g, "\\$&"))
    .join("|");
  return value.replace(
    new RegExp("(?<![\\p{L}\\p{N}_])(?:" + words + ")(?![\\p{L}\\p{N}_])", "gu"),
    (name) => names[name],
  );
}
// Decorate reading text only. Never feed annotations back to editing or signing.
function describe(value, r = active) {
  const text = displayText(value, r);
  if (!text || !directoryUsers.length) return text;
  const titles = new Map(
    directoryUsers.filter((p) => p.title && p.name).map((p) => [p.name, p.title]),
  );
  const names = [...titles.keys()]
    .sort((a, b) => b.length - a.length)
    .map((n) => n.replace(/[.*+?^$\x7b\x7d()|[\]\\]/g, "\\$&"))
    .join("|");
  if (!names) return text;
  const seen = new Set();
  return text.replace(
    new RegExp("(?<![\\p{L}\\p{N}_])(?:" + names + ")(?![\\p{L}\\p{N}_])", "gu"),
    (name, index) => {
      if (seen.has(name)) return name;
      seen.add(name);
      const title = titles.get(name);
      return text.slice(index + name.length).startsWith(" (" + title + ")")
        ? name
        : name + " (" + title + ")";
    },
  );
}
function displayActor(name, r = active) {
  if (directoryUsers.some((p) => p.name === name) || fakePerson(name)) return name;
  if (!name) return name;
  const alias = Object.keys(r?.displayAliases || {}).find(
    (key) => key.toLowerCase() === name.toLowerCase(),
  );
  return alias ? r.displayAliases[alias] : visibleName(name);
}
function evidenceNotice() {
  return fakePerson(operator)
    ? '<p class="alert">Evidence recorded by a fake person is labeled simulated.</p>'
    : "";
}
let linkedDocsEnabled = false;
// Plans still being drafted. They show as placeholders until their promises are saved.
let imports = [];
const awaited = new Set();
const drafts = new Map();
const removedImports = new Set(JSON.parse(sessionStorage.getItem("asexec-removed-imports") || "[]"));
const pendingImports = () => imports.filter((x) => !x.run);
const wantedRun = () => new URLSearchParams(location.search).get("run");
function noteImports(found = []) {
  const key = (list) => JSON.stringify(list.map((x) => [x.id, x.run, x.error]));
  const before = key(imports);
  imports = found
    .filter((x) => !removedImports.has(x.id))
    .map((x) => ({ ...x, since: Date.now() - x.seconds * 1000 }));
  for (const x of pendingImports()) if (!x.error) awaited.add(x.id);
  return key(imports) !== before;
}
// Show finished imports without interrupting someone who has moved on to other work.
async function syncImports(found) {
  const changed = noteImports(found);
  const ready = imports.filter((x) => x.run && awaited.delete(x.id));
  if (ready.length) await loadBoard();
  const shown = ready.find((x) => x.id === wantedRun() || x.run === active?.id);
  if (shown) return showImported(shown.run);
  if (ready.length) toast(ready.map((x) => x.title).join(", ") + " is ready");
  if (changed && !active && !showingPeople()) openRun(wantedRun());
}
function showImported(run) {
  openRun(run);
  reviewBatch("promise");
  completeAction({ kind: "addPlan" });
}
async function startImport(action) {
  if (busy) return;
  busy = true;
  $("error").textContent = "";
  const stop = agentProgress(action);
  try {
    const { job } = await api(
      { operator, administrator, operationId: crypto.randomUUID(), ...action },
      "/board",
    );
    drafts.set(job, action);
    // A wrong link usually fails at once. Keep the form open just long enough to say so.
    for (const wait of [60, 150, 300, 600]) {
      await new Promise((resolve) => setTimeout(resolve, wait));
      const result = await api(null, "/job?id=" + job);
      if (result.error) throw Error(result.error);
      if (!result.done) continue;
      await loadBoard(result.view);
      drawer.close();
      return showImported(result.run);
    }
    await loadBoard();
    drawer.close();
    // Show it importing in the list, beside the other experiments.
    openRun();
  } catch (e) {
    fail(e);
  } finally {
    stop();
    busy = false;
  }
}
const importTime = (x) => {
  const seconds = Math.max(0, Math.floor((Date.now() - x.since) / 1000));
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
};
function importPage(x) {
  const heading = (headline, lines, tone, next) =>
    '<div class="heading"><div class="title"><h1 class="clip">' +
    escape(x.title) +
    '</h1></div><section class="status ' +
    tone +
    '" role="status"><strong>' +
    headline +
    "</strong>" +
    lines +
    '</section><section class="workflow" aria-label="Next step">' +
    next +
    "</section></div>";
  if (x.error) {
    main.innerHTML =
      heading(
        "Import failed",
        "<span>" + escape(x.error) + "</span><span>Nothing was saved.</span>",
        "failed",
        '<div class="actions">' +
          button("retryImport", "Try again", "primary") +
          button("removeImport", "Remove") +
          "</div>",
      );
    $("retryImport").onclick = () => {
      addDocument();
      const draft = drafts.get(x.id);
      $("docName").value = x.title;
      $("docURL").value = draft?.url || draft?.source || "";
      $("docURL").dispatchEvent(new Event("input"));
    };
    $("removeImport").onclick = () => {
      removedImports.add(x.id);
      sessionStorage.setItem("asexec-removed-imports", JSON.stringify([...removedImports]));
      imports = imports.filter((other) => other.id !== x.id);
      openRun();
    };
    return;
  }
  main.innerHTML =
    heading(
      "Importing promises…",
      "<span>You can leave this page. It keeps working.</span>",
      "importing",
      '<span class="next-label">Nothing for you to do</span><span>Your promises appear below when they are ready.</span>',
    ) +
    '<div class="box"><div class="agent-progress"><i></i><span>Working on the promises. Usually under 2 minutes, up to 10 for longer plans.</span><small data-import="' +
    escape(x.id) +
    '" aria-hidden="true">' +
    importTime(x) +
    '</small></div><table class="importing" aria-hidden="true"><tbody>' +
    "<tr><td><i></i></td><td><i></i></td><td><i></i></td></tr>".repeat(4) +
    "</tbody></table></div>";
}
setInterval(() => {
  for (const clock of document.querySelectorAll("[data-import]")) {
    const x = imports.find((other) => other.id === clock.dataset.import);
    if (x) clock.textContent = importTime(x);
  }
}, 1000);
async function loadBoard(view) {
  const data = view || (await api(null, "/board"));
  if (teamGateway) {
    operator = data.authenticatedName;
    linkedDocsEnabled = !!data.linkedDocsEnabled;
    administrator = true;
    keysHere = !!data.keysHere;
    localKey = !!data.localKey;
    switching = !!data.switching;
    noteImports(data.imports);
  }
  runs = data.runs;
  directoryUsers = data.people;
  demoPeople = data.demoPeople || samplePeople;
  if (!teamGateway && operator && visibleName(operator) !== operator) {
    operator = visibleName(operator);
    sessionStorage.setItem("asexec-operator", operator);
    administrator = false;
    teamKey = null;
  }
  // Display current names without rewriting the signed packets or historical events.
  for (const r of runs) {
    originalRegisters.set(r, structuredClone(r));
    for (const key of Object.keys(r.sources || {}))
      r.sources[key] = displayText(r.sources[key], r);
    r.roles = Object.fromEntries(
      Object.entries(r.roles || {}).map(([name, title]) => [displayActor(name, r), title]),
    );
    for (const change of r.history || []) {
      for (const field of ["text", "owners", "need", "new", "reason"]) {
        if (typeof change[field] === "string") change[field] = displayText(change[field], r);
      }
      if (change.original) {
        change.original.note = displayText(change.original.note, r);
        for (const signer of change.original.signers || [])
          signer.name = displayActor(signer.name, r);
      }
    }
    if (r.agentSummary) r.agentSummary = displayText(r.agentSummary, r);
    if (r.review) r.review = r.review.map((note) => displayText(note, r));
    for (const p of r.rows) {
      for (const key of ["text", "summary", "need", "note"])
        if (p[key]) p[key] = displayText(p[key], r);
      if (p.deletion) p.deletion.reason = displayText(p.deletion.reason, r);
      for (const signer of p.signers) {
        if (signer.name !== displayActor(signer.name, r)) signer.originalName = signer.name;
        signer.name = displayActor(signer.name, r);
      }
      if (p.request?.names) p.request.names = p.request.names.map((n) => displayActor(n, r));
      if (p.deletion) p.deletion.role = displayActor(p.deletion.role, r);
    }
    r.blockers = (r.blockers || []).map((msg) =>
      displayText(msg.split(" · ").map(visibleName).join(" · "), r),
    );
  }
  keyEvents = data.directoryHistory || [];
  boardRevision = data.revision;
  showOperator();
}
async function sendBoard(action) {
  action = { operator, administrator, operationId: crypto.randomUUID(), ...action };
  if (!action.operator) throw Error("Choose your name before making changes.");
  let response;
  try {
    response = await api(action, "/board");
  } catch (e) {
    if (!(e instanceof TypeError || e instanceof SyntaxError)) throw e;
    response = await api(action, "/board");
  }
  if (response.job) {
    for (let attempt = 0; attempt < 4000; attempt++) {
      if (attempt) await new Promise((resolve) => setTimeout(resolve, attempt < 12 ? 65 : 900));
      const job = await api(null, "/job?id=" + response.job);
      if (job.error) throw Error(job.error);
      if (job.done) return job;
    }
    throw Error("Still drafting. The promises will appear here when they are ready.");
  }
  return response;
}
async function submitKey(data) {
  const stop = agentProgress({ kind: data.kind || "upload" });
  try {
    const { view } = await sendBoard({ kind: "upload", ...data });
    await loadBoard(view);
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
      revise: "Checking the original document and preparing a new revision",
      identity: "Recording your name",
      updateSource: "Reading the revised plan and rebuilding promises",
      addPlan: "Drafting the promises · usually under 2 minutes",
      report: "Reviewing evidence and requesting signatures",
      extract: "Reading the plan and reviewing promises",
      request:
        active?.sourceType === "snapshot"
          ? "Preparing signature requests"
          : action.phase === "promise"
            ? "Saving accepted promises to Google Docs"
            : "Checking the source and preparing requests",
      decide: "Verifying signatures against the assigned keys",
      result: "Saving evidence",
      verifyPre: "Checking readiness",
      beginPost: "Recording the completed run",
      verifyPost: "Checking evidence after the run",
      approveKey: "Approving the verified public key",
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
function extracted(r) {
  const sent = r.rows.every((p) => p.promiseRequest);
  return (
    r.rows.length + " promises extracted · " + (sent ? "signatures requested" : "signers needed")
  );
}
function completeAction(action) {
  const r = active;
  const n = action.fakeChoice || action.localChoice ? 1 : action.decisions?.length;
  const label = r.sourceChanged
    ? "Source changed · review required"
    : {
        snapshot: "Plan saved",
        updateSource: r.events.at(-1)?.kind === "restoreSource"
          ? "Original source restored · signatures checked"
          : r.title + " updated · " + extracted(r),
        addPlan: extracted(r),
        revise: "New revision started",
        report: "Evidence recorded · signatures requested",
        document: "Plan added · ready to extract",
        extract: extracted(r),
        request: "Signature requests created",
        publish: "Promises saved to the " + (r.publication?.mode === "private copy" ? "private copy" : "Google Doc"),
        decide:
          n +
          (n === 1 ? " signature verified" : " signatures verified") +
          (r.simulationComplete
            ? " · simulation verified"
            : r.post
              ? " · fully complete"
              : r.readyCheck && !r.runRecord
                ? " · ready to run"
                : ""),
        result: "Evidence saved · signatures requested",
        verifyPre: r.pre ? "Ready to run" : "Work needed before run",
        beginPost: "Run recorded",
        verifyPost: r.simulationComplete
          ? "Simulation verified · no experiment ran"
          : r.post
            ? "Fully complete"
            : "Work needed after run",
      }[action.kind] || "Saved to Experiment history";
  if (drawer.open) {
    const status = document.createElement("div");
    status.className = "agent-complete";
    status.setAttribute("role", "status");
    status.textContent = label;
    drawer.querySelector(".panelhead").after(status);
  } else toast(label);
}
async function dispatch(action, afterSave) {
  if (busy) return;
  busy = true;
  if ($("error")) $("error").textContent = "";
  const stop = agentProgress(action);
  let saved = false;
  try {
    const { run, view } = await sendBoard(
      ["addPlan", "updateSource"].includes(action.kind)
        ? action
        : { ...action, run: active.id, revision: active.revision },
    );
    await loadBoard(view);
    drawer.close();
    openRun(run);
    saved = true;
    if (active.sourceChanged || action.kind.startsWith("verify")) return checks();
    if (action.kind === "publish") return workflowStep(0);
    if (action.kind === "updateSource" && active.events.at(-1)?.kind === "restoreSource") return checks();
    if (afterSave) return afterSave();
    if (["extract", "addPlan", "updateSource", "revise"].includes(action.kind))
      return reviewBatch("promise");
    if (action.kind === "beginPost" && !active.rows.some((p) => p.phase === "post"))
      return checks();
    if (action.kind === "beginPost") return reviewBatch(action.phase || "post");
    if (["request", "report"].includes(action.kind)) {
      const task = nextTask(active);
      if (task.step === "waiting") return;
      if (action.entriesOnly && ![3, 5, 8].includes(task.step)) return;
      return decisions(
        action.phase === "promise" ? "promise" : "evidence",
        active.rows.filter((p) => action.phase === "promise" || p.phase === action.phase),
      );
    }
    const p =
      action.kind === "add" ? active.rows.at(-1) : active.rows.find((x) => x.id === action.id);
    if (p) {
      markSelection(
        [...main.querySelectorAll("tr[data-id]")].findIndex((tr) => tr.dataset.id === p.id),
        true,
      );
      // Another change would void a signature, so never open signing straight after a change.
      if (["add", "edit"].includes(action.kind))
        return nextTask(active).step === "assign" ? doNext() : undefined;
      inspect(p);
      if (action.kind === "comment" && $("reviewDetails")) $("reviewDetails").open = true;
    }
  } catch (e) {
    fail(e);
  } finally {
    stop();
    busy = false;
    if (saved) completeAction(action);
  }
}
const updateNotice =
  "Changes in this Doc update the promises by themselves, about a minute after the last edit. New signatures are then requested. Previous versions stay in history.";
function canUpdateSource(r) {
  return (
    r.managed &&
    r.plan &&
    r.sourceType !== "snapshot" &&
    !r.imported &&
    !r.archived &&
    !r.runRecord &&
    !r.finished
  );
}
function canExtract(r) {
  return r.sourceType === "snapshot" && r.editable && !r.archived && !r.rows.length;
}
function matchDocument() {
  const field = $("docURL");
  if (!field) return;
  const add = $("extractPlan") || $("save");
  const notice = document.createElement("p");
  (field.closest(".picker") || field).after(notice);
  field.addEventListener("input", () => {
    const url = field.value.trim();
    const doc = /^https:\/\/docs\.google\.com\/document\/d\/([\w-]+)(?=[/?#]|$)/.exec(url)?.[1];
    const matches = runs.filter((r) => doc && r.doc === doc && canUpdateSource(r));
    const match = matches.length === 1 ? matches[0] : null;
    notice.textContent = match
      ? "Linked to " + match.title + ". " + updateNotice
      : matches.length > 1
        ? "Multiple open experiments use this source. No changes made."
        : "";
    notice.hidden = !matches.length;
    $("addHelp").hidden = !!matches.length;
    $("error").textContent = "";
    const name = $("docName");
    (name.closest(".picker") || name).hidden = !!matches.length;
    drawer.querySelector('label[for="docName"]').hidden = !!matches.length;
    add.hidden = !!matches.length;
    if (!$("updateSource")) return setPanelKeys();
    $("updateSource").hidden = !match;
    $("updateSource").onclick = match
      ? () => dispatch({ kind: "updateSource", url, sourceToken: match.sourceToken })
      : null;
    setPanelKeys();
  });
  notice.hidden = true;
}
const isLink = (text) => /^https?:\/\/\S+$/.test(text.trim());
function addDocument() {
  if (teamGateway) {
    panel(
      "Add plan",
      input("docName", "Experiment name") +
        area("docURL", linkedDocsEnabled ? "Google Doc link" : "Plan text", "", linkedDocsEnabled ? 2 : 10) +
        "<p id=addHelp>AsExec drafts the promises and requests the signatures. This usually takes under 2 minutes." +
        (linkedDocsEnabled ? " No Google Doc? Paste the plan text instead." : "") +
        "</p>" +
        errors(),
      button("cancel", "Cancel") +
        button("extractPlan", "Add plan", "primary") +
        (linkedDocsEnabled
          ? '<button id="updateSource" class="primary" hidden>Update from source</button>'
          : ""),
    );
    $("cancel").onclick = () => drawer.close();
    $("extractPlan").onclick = () => {
      const title = $("docName").value.trim();
      const source = $("docURL").value;
      const url = isLink(source) ? source.trim() : "";
      if (!title) return fail(Error("Name the experiment."));
      if (!source.trim())
        return fail(Error(linkedDocsEnabled ? "Paste a Google Doc link." : "Paste the plan text."));
      if (url && !linkedDocsEnabled)
        return fail(Error("Google Doc links are off on this gateway. Paste the plan text."));
      return startImport({ kind: "addPlan", title, ...(url ? { url } : { source }) });
    };
    matchDocument();
    $("docName").focus();
    return;
  }
  panel(
    "Add plan",
    input("docName", "Experiment name") +
      input("docURL", "Google Doc link") +
      "<p id=addHelp>AsExec drafts the promises from this Doc.</p>" +
      errors(),
    button("cancel", "Cancel") +
      button("save", "Add plan", "primary") +
      '<button id="updateSource" class="primary" hidden>Update from source</button>',
  );
  $("cancel").onclick = () => drawer.close();
  $("save").onclick = () =>
    dispatch({
      kind: "addPlan",
      url: $("docURL").value,
      title: $("docName").value,
    });
  choices(
    "docName",
    runs.map((r) => r.title),
  );
  choices(
    "docURL",
    runs
      .filter((r) => r.doc && r.sourceType !== "snapshot")
      .map((r) => "https://docs.google.com/document/d/" + r.doc + "/edit"),
  );
  matchDocument();
  $("docName").focus();
}
function managedPromise(p) {
  const parts = promiseParts(p?.text);
  form(
    p,
    p ? "Edit " + p.id : "Add promise",
    input("promiseTitle", "Title", p?.summary) +
      area("text", "Do · one step per line", parts.steps.join("\n"), Math.max(3, parts.steps.length + 1)) +
      '<div id="requirement">' +
      input("need", "Proof", p?.need) +
      "</div>" +
      input("promiseWhen", "When", parts.when) +
      input("promiseWhy", "Why", parts.why) +
      options("phase", "Proof due", Object.entries(phases), p?.phase || "before") +
      input(
        "names",
        "Required signers, separated by commas",
        p?.signers.map((s) => s.name).join(", "),
      ) +
      "<small>Type a name or title. Use Enter to select and a comma to add another signer.</small>" +
      input("clauses", "Where the plan says this · C2 is section C2, L68 is line 68", p?.clauses?.join(" ")) +
      (p ? area("reason", "Why is it changing?") : "") +
      (p
        ? "<p>Only " + p.id + " needs signing again. Other promises keep their signatures and evidence.</p>"
        : "<p>Only this promise needs signing. Other promises keep their signatures and evidence.</p>"),
    p ? "Save revision" : "Add promise",
    () => ({
      kind: p ? "edit" : "add",
      title: $("promiseTitle").value.trim(),
      text: promiseText($("text").value, $("promiseWhen").value, $("promiseWhy").value),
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
  ["Plan", "View the plan or update it from its source."],
  ["Extract", "Ask the agent to identify promises, timing, signers and evidence."],
  ["Promises", "Read the promises. Signature requests are sent automatically."],
  ["Sign promises", "Approve or decline individual promises as the assigned signer."],
  [
    "Before run · Evidence",
    "Record outcomes and evidence before the run, then request signatures.",
  ],
  ["Before run · Sign evidence", "Sign or decline evidence before the run."],
  ["Check readiness", "Recheck the source and verify signatures. Never launches a run."],
  ["After run · Evidence", "Record the finish time and collect evidence."],
  ["After run · Sign evidence", "Sign or decline evidence after the run."],
  ["Verify", "Verify evidence after the run and report completion."],
];
const errors = () => '<div id="error" role="status" class="alert"></div>';
function revisionWarning() {
  return "<p>Saving starts a new revision. The imported version stays in Experiment history with its evidence and decisions. All promises will need fresh signatures and evidence.</p>";
}
function revisionForm() {
  panel(
    "Start a new revision",
    revisionWarning() + errors(),
    button("cancel", "Cancel") + button("revise", "Start revision", "primary"),
  );
  $("cancel").onclick = () => drawer.close();
  $("revise").onclick = () => dispatch({ kind: "revise", startRevision: true });
}
function quantity(n, noun) {
  return n + " " + (n === 1 ? noun : noun === "person" ? "people" : noun + "s");
}

// All roles use the same decision order. Only the server's verified packets
// make an assignment signable. A suggestion never grants permission.
function nextTask(r) {
  const task = (title, hint, label, step, row, tone = "") => ({
    title,
    hint,
    label,
    step,
    row,
    tone,
  });
  const report = task(
    "Fully complete",
    "All required signatures and evidence are verified.",
    "View final report",
    "checks",
  );
  if (r.archived)
    return task(
      "Deleted",
      "The record is kept. Restore it to make changes.",
      "Restore experiment",
      "restore",
    );
  if (r.imported)
    return r.post
      ? report
      : task(
          "Saved experiment",
          "Review the imported record. Start a revision only to collect new signatures.",
          "View saved record",
          "checks",
        );
  if (r.sourceChanged)
    return task(
      "The source plan changed",
      r.runRecord
        ? "Restore the original document, then check it again."
        : r.sourceStatus?.error ||
            (r.sourceStatus?.updating
              ? "Updating the promises now. New signatures are then requested. Nothing to do."
              : r.sourceStatus
                ? "The promises update by themselves about a minute after the last edit. Nothing to do."
                : "Update the promises from the linked document."),
      r.runRecord || !r.sourceStatus ? "Review changed plan" : "View plan",
      0,
      null,
      "blocked",
    );
  if (!r.plan)
    return task(
      "Read the plan",
      "The agent will find the promises and who needs to sign.",
      "Extract promises",
      1,
    );
  if (r.runRecord && !r.pre)
    return task(
      "Earlier approval is no longer valid",
      "A missing approval cannot be backdated.",
      "View failed checks",
      "checks",
      null,
      "failed",
    );
  if (r.post) return report;
  if (r.simulationComplete)
    return task(
      "Simulation verified",
      "Review the simulated evidence and signatures.",
      "View report",
      "checks",
    );
  if (!r.rows.length)
    return task(
      "Add the first promise",
      "Describe the commitment and choose who must sign.",
      "Add promise",
      "add",
    );
  const deletion =
    r.rows.find((p) => p.deletion?.role === operator) || r.rows.find((p) => p.deletion);
  if (deletion) {
    const mine = deletion.deletion.role === operator;
    if (deletion.signers.some((s) => s.packets?.delete))
      return task(
        mine
          ? "Decide whether to delete " + deletion.id
          : "Deletion requested for " + deletion.id,
        mine
          ? "Read the reason before you approve or decline."
          : "Waiting for " + deletion.deletion.role + " to decide.",
        "Review deletion",
        "delete",
        deletion,
        mine ? "" : "waiting",
      );
  }
  const people = new Set(
    [...directoryUsers, ...demoPeople]
      .filter((p) => ["Approved", "Demo"].includes(p.status))
      .map((p) => p.name),
  );
  for (const p of r.rows) {
    if (!p.signers.length)
      return task(
        "Choose a signer for " + p.id,
        "Enter a name under Required signers.",
        "Assign signer",
        "assign",
        p,
        "blocked",
      );
    const missing = p.signers.find((s) => !people.has(s.name));
    if (missing)
      return task(
        "Missing key for " + missing.name,
        p.id + " needs an approved public key before signing.",
        "Resolve missing key",
        "key",
        p,
        "blocked",
      );
  }
  if (!r.runRecord && r.pre)
    return r.readyCheck
      ? task(
          "Run the experiment",
          "Run it outside AsExec. When it ends, come back and record it.",
          "Record completed run",
          7,
        )
      : task(
          "Verify readiness",
          "Check the plan, evidence and signatures before running.",
          "Check readiness",
          6,
        );
  const promise = !r.promisesSigned;
  const phase = promise ? "promise" : r.runRecord ? "post" : "before";
  const rows = r.rows.filter((p) => promise || p.phase === phase);
  const kind = promise ? "promise" : "evidence";
  const declined = rows.find((p) =>
    p.signers.some((s) => (promise ? s.status === "rejected" : s.resultAt && !s.result)),
  );
  if (declined)
    return task(
      declined.id + " · " + (promise ? "Promise" : "Evidence") + " declined",
      "Review the decision before editing or requesting fresh signatures.",
      promise ? "Review declined promise" : "Review declined evidence",
      "declined",
      declined,
      "failed",
    );
  const failed =
    !promise &&
    rows.find((p) => p.note && p.outcome !== "fulfilled" && p.signers.every((s) => s.result));
  if (failed)
    return task(
      failed.id + " · Evidence did not pass",
      "Review the outcome. Update it only when you have new evidence.",
      "Correct evidence",
      "correct",
      failed,
      "failed",
    );
  const pending = rows.flatMap((p) => p.signers.filter((s) => s.packets?.[kind]));
  const mine = count(pending, (s) => s.name === operator);
  if (mine) {
    const others = pending.length - mine;
    return task(
      "Review your " + quantity(mine, promise ? "promise" : "evidence item"),
      (promise
          ? "Sign each promise you agree to."
          : "Check each outcome and its evidence before signing.") +
        (others ? " " + quantity(others, "other signature") + " pending." : ""),
      "Sign " + quantity(mine, promise ? "promise" : "evidence item"),
      promise ? 3 : phase === "before" ? 5 : 8,
    );
  }
  if (!promise && rows.some((p) => !p.note)) {
    const missing = count(rows, (p) => !p.note);
    return task(
      phases[phase] +
        " · " +
        quantity(missing, "promise") +
        " need" +
        (missing === 1 ? "s" : "") +
        " evidence",
      "Say what happened. AsExec then asks the signers to sign.",
      "Record evidence for " + quantity(missing, "promise"),
      phase === "before" ? 4 : 7,
    );
  }
  if (pending.length) {
    return task(
      "Waiting for " + nameList(pending.map((s) => s.name)),
      "To speed it up, ask them to open AsExec and sign.",
      "See what’s unsigned",
      "waiting",
      null,
      "waiting",
    );
  }
  if (promise) {
    const changed = r.version > 1 || r.rows.some((p) => p.edited);
    return task(
      changed ? "Review the revised promises" : "Check " + quantity(rows.length, "promise"),
      "These signatures have not been requested yet.",
      changed ? "Review changes" : "Review promises",
      2,
    );
  }
  return task(
    phases[phase] + " · Evidence recorded",
    "Check the evidence, then request signatures.",
    "Review evidence",
    phase === "before" ? 4 : 7,
  );
}
function guidance(next) {
  return (
    '<div class="guidance ' +
    next.tone +
    '">' +
    (next.title ? "<strong>" + escape(next.title) + "</strong>" : "") +
    "<span>" +
    escape(next.hint) +
    "</span></div>"
  );
}
function nameList(names) {
  const unique = [...new Set(names)];
  const shown = unique.length > 3 ? [...unique.slice(0, 2), unique.length - 2 + " others"] : unique;
  return shown.length > 1 ? shown.slice(0, -1).join(", ") + " and " + shown.at(-1) : shown.join("");
}
// One headline, what is missing, and who has to act. Gates come from the server's checks.
function experimentStatus(r, next) {
  const ended = !!r.runRecord;
  const rows = r.rows.filter((p) => p.phase === (ended ? "post" : "before"));
  const unassigned = count(r.rows, (p) => !p.signers.length);
  const unrecorded = count(rows, (p) => !p.note);
  const unsigned =
    count(allSigners(r), (s) => s.status !== "approved") +
    rows.filter((p) => p.note).reduce((n, p) => n + count(p.signers, (s) => !s.result), 0);
  const missing = [
    unassigned && quantity(unassigned, "signer name"),
    unsigned && quantity(unsigned, "signature"),
    unrecorded && quantity(unrecorded, "evidence item"),
  ].filter(Boolean);
  const todo = missing.length ? "Still missing: " + missing.join(", ") : next.title;
  const [tone, headline, why] = r.archived
    ? ["later", "Deleted", "The record is kept"]
    : r.stopped
      ? ["failed", "Stopped", next.title]
      : ended && !r.pre
        ? ["failed", "Problem with this run", next.title]
        : r.sourceChanged
          ? ["incomplete", ended ? "Run ended. Not finished yet" : "Don’t run yet", "The plan changed"]
          : r.post
            ? ["passed", "All done", "The run ended and everything is signed"]
            : r.simulationComplete
              ? ["later", "Practice done", "Simulated evidence only. No experiment ran"]
              : r.imported
                ? ["later", "Saved record", "Imported from an earlier register"]
                : ended
                  ? ["incomplete", "Run ended. Not finished yet", todo]
                  : r.pre && r.readyCheck
                    ? ["passed", "OK to run now", "Everything needed before the run is done"]
                    : r.pre
                      ? ["incomplete", "Almost ready", "Only the final check is left"]
                      : ["incomplete", "Don’t run yet", todo];
  const waiting = r.rows.flatMap((p) =>
    p.signers.filter((s) => s.packets && Object.keys(s.packets).length && s.name !== operator),
  );
  const mine = next.tone !== "waiting" && next.step !== "checks" && !r.archived;
  return (
    '<button class="status ' +
    tone +
    '" data-check="0" data-pre="' +
    !!r.pre +
    '" data-post="' +
    !!r.post +
    '" title="See every check"><strong>' +
    headline +
    "</strong><span>" +
    escape(why) +
    "</span><span><b>You:</b> " +
    escape(mine ? (next.label === "Record completed run" ? next.title : next.label) : "Nothing to do") +
    "</span><span><b>Others:</b> " +
    escape(
      waiting.length ? nameList(waiting.map((s) => s.name)) + " must sign" : "Nothing to do",
    ) +
    "</span></button>"
  );
}
function workflowBar(next) {
  const act = next.tone !== "waiting" && next.step !== "checks";
  // The button already says it all for signing and recording evidence.
  const plain = !next.tone && /^(Sign \d|Record evidence|View final)/.test(next.label);
  return (
    '<section class="workflow' +
    (act ? " act" : "") +
    '" aria-label="Next step"><span class="next-label">' +
    (!act
      ? "Nothing for you to do"
      : next.label === "Record completed run"
        ? "Run it, then click"
        : "Do this now") +
    "</span>" +
    '<div id="nextReason">' +
    guidance(plain ? { ...next, title: "" } : next) +
    (active?.sourceStatus?.error && !active.sourceChanged
      ? '<p class="alert">' + escape(active.sourceStatus.error) + "</p>"
      : "") +
    "</div>" +
    '<button id="nextTask" aria-describedby="nextReason" class="' +
    (act ? "primary" : "secondary") +
    '"><span>' +
    escape(next.label) +
    "</span>" +
    (act ? '<span aria-hidden="true">→</span>' : "") +
    "</button>" +
    "</section>"
  );
}
function doNext() {
  const next = nextTask(active);
  const p = next.row;
  switch (next.step) {
    case "restore":
      return managePlan("restore");
    case "waiting":
      return decisions(active.promisesSigned ? "evidence" : "promise", active.rows);
    case "checks":
      return checks();
    case "add":
      return managedPromise();
    case "assign":
      return managedPromise(p);
    case "correct":
      return resultForm(p);
    case "declined":
      return inspect(p);
    case "delete":
      return p.deletion.role === operator ? decisions("delete", [p]) : inspect(p);
    case "key": {
      panel(
        "Resolve missing key",
        guidance(next) +
          "<p>Open People &amp; keys to upload or replace the public key. An administrator must approve it. Then return to this experiment.</p>" +
          errors(),
        (active.editable && !p.deletion ? button("assignSigner", "Change signer") : "") +
          button("openPeople", "Open People & keys", "primary"),
      );
      if ($("assignSigner")) $("assignSigner").onclick = () => managedPromise(p);
      $("openPeople").onclick = () => {
        drawer.close();
        $("people").click();
      };
      return;
    }
    default:
      return workflowStep(next.step);
  }
}
function managePlan(kind) {
  const edit = kind === "updatePlan";
  const title = edit
    ? "Edit plan"
    : kind === "archive"
      ? "Delete experiment"
      : "Restore experiment";
  panel(
    title,
    (edit
      ? input("docName", "Experiment name", active.title) +
        area("sourcePlan", "Plan text", active.sourceText, 8) +
        "<p>Keep existing promise assignments. Recheck all source references. Saving clears current evidence and signatures. History preserves earlier versions.</p>"
      : "<p>" +
        escape(active.title) +
        (kind === "archive"
          ? " will move to Deleted. Its record and signatures are kept, and you can restore it."
          : " will reopen for changes.") +
        "</p>") +
      area("reason", "Reason") +
      errors(),
    button("back", "Cancel") + button("save", edit ? "Save revision" : title, "primary"),
  );
  $("back").onclick = () => workflowStep(0);
  $("save").onclick = () =>
    dispatch({
      kind,
      reason: $("reason").value,
      ...(edit ? { title: $("docName").value, source: $("sourcePlan").value } : {}),
    });
}
function workflowStep(i) {
  const r = active,
    phase = i < 6 ? "before" : "post";
  if (i === 0) {
    const update = canUpdateSource(r);
    const publish =
      r.managed &&
      r.editable &&
      r.sourceType !== "snapshot" &&
      !r.sourceChanged &&
      r.publishedVersion !== r.version &&
      r.rows.length > 0 &&
      r.rows.every((p) => p.signers.length);
    panel(
      "Plan",
      r.sourceType === "snapshot"
        ? "<section><h2>" +
            escape(r.title) +
            "</h2><p class=source>" +
            escape(r.sourceText) +
            "</p>" +
            jsonBlock("Plan SHA-256", r.plan) +
            "</section>"
        : `<section><h2>${escape(r.title)}</h2><a href="https://docs.google.com/document/d/${escape(r.doc)}/edit" rel="noreferrer" target="_blank">Open source plan ↗</a>${r.publication ? "<p>Accepted promises · v" + r.publishedVersion + " · " + r.publication.mode + "</p>" + (r.publication.mode === "private copy" ? '<a target="_blank" rel="noreferrer" href="https://docs.google.com/document/d/' + escape(r.publication.document) + '/edit">Open working copy ↗</a>' : "") : ""}${r.plan ? jsonBlock("Plan SHA-256", r.plan) : ""}</section>` +
            (r.sourceStatus?.error ? "<p class=alert>" + escape(r.sourceStatus.error) + "</p>" : "") +
            (update ? "<p>" + updateNotice + "</p>" : "") +
            (publish
              ? "<p>Optional · Save the promises at the end of this Doc, or in a private copy if it is view-only. Anyone with access to it can read the promises and signer names.</p>"
              : "") +
            errors(),
      (teamGateway
        ? button("archivePlan", r.archived ? "Restore experiment…" : "Delete experiment…") +
          (r.sourceType === "snapshot" && r.editable ? button("editPlan", "Edit plan…") : "")
        : "") +
        (publish ? button("publish", "Save promises to Google Doc") : "") +
        (r.sourceChanged ? "" : button("newDoc", "Add plan")) +
        (canExtract(r) ? button("extract", "Extract promises", "primary") : "") +
        (update ? button("updateSource", r.sourceStatus ? "Update now" : "Update from source") : "") +
        (r.runRecord && r.sourceChanged
          ? button("verifySource", "Check original source", "primary")
          : ""),
    );
    if ($("archivePlan"))
      $("archivePlan").onclick = () => managePlan(r.archived ? "restore" : "archive");
    if ($("editPlan")) $("editPlan").onclick = () => managePlan("updatePlan");
    if ($("publish")) $("publish").onclick = () => dispatch({ kind: "publish" });
    if ($("newDoc")) $("newDoc").onclick = addDocument;
    if ($("extract")) $("extract").onclick = () => dispatch({ kind: "extract" });
    if (update)
      $("updateSource").onclick = () =>
        dispatch({
          kind: "updateSource",
          url: "https://docs.google.com/document/d/" + r.doc + "/edit",
          sourceToken: r.sourceToken,
        });
    if ($("verifySource")) $("verifySource").onclick = () => dispatch({ kind: "verifyPost" });
    return;
  }
  if (r.imported) {
    if (i === 6 || i === 9) return checks();
    return reviewBatch(i <= 3 ? "promise" : i <= 5 ? "before" : "post");
  }
  if (i === 1 || !r.plan) {
    if (r.plan && !canExtract(r)) return reviewBatch("promise");
    panel(
      "Extract promises",
      "<p>Read the plan, propose one duty per deadline and flag unclear assignments. Signatures are requested once every promise has a signer with an approved key.</p>" +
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
            : "Verify readiness first.") +
          "</p>",
        button("goChecks", "Check details"),
      );
      $("goChecks").onclick = checks;
      return;
    }
    if (i === 7 && !r.runRecord) {
      panel(
        "After run",
        "<p>Ready to run. Recording the finish locks earlier promises and evidence.</p>" +
          (area("reference", "Which run was this?") +
            '<p class="sub">Describe it in a few words, for example “First agent test, stopped early”. If you have a run ID or a link to the results, add it. You do not need one.</p>' +
            '<label for="finished">When did it finish? (UTC)</label><input type="datetime-local" step="0.001" id="finished">' +
            button("finishNow", "Use current time")) +
          errors(),
        button("beginPost", "Record completed run", "primary"),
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
    workflow[i][0],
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
  const next = nextTask(active);
  const blocked = ["key", "assign", "delete"].includes(next.step);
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
    promise ? "Review promises" : phases[phase] + " · Evidence",
    "<section><h3>" +
      rows.length +
      (promise
        ? rows.length === 1
          ? " promise"
          : " promises"
        : (rows.length === 1 ? " evidence item · " : " evidence items · ") + gaps + " missing") +
      "</h3>" +
      (promise && active.agentReview
        ? sub("Agent review · " + active.agentReview.passes + " passes · last three unchanged")
        : "") +
      (!promise && editable ? evidenceNotice() : "") +
      notes.map((x) => "<p>" + escape(x) + "</p>").join("") +
      (active.imported
        ? "<p>Saved evidence from the imported register. Open a promise to inspect the decisions. Start a new revision to collect fresh signatures.</p></section>"
        : blocked
          ? guidance(next) + "</section>"
          : editable && due
            ? promise
              ? "<p>Edit a promise to change it, or request the missing signatures again.</p></section>"
              : "<p>Saving requests the evidence signatures.</p></section>"
            : "</section>") +
      rows
        .map(
          (p) => `<section><h3>${p.id} · ${escape(promiseName(p))}</h3>${promiseFields(p)}
 ${sourceText(p)}
 <p class="sub">${escape(p.signers.map((s) => personLabel(s.name, p)).join(", "))}</p>
 ${promise ? "" : "<p>" + escape(p.note ? p.outcome + " · " + p.note : "Missing") + "</p>"}
 ${
   !promise && editable && !p.note
     ? options("outcome" + p.id, "Outcome", [
         ["", "Choose outcome"],
         ["fulfilled", "Fulfilled"],
         ["violated", "Violated"],
         ["blocked", "Blocked"],
         ["not verified", "Not verified"],
       ]) + area("note" + p.id, "Observation and evidence", "", 2)
     : ""
 }
 <button data-open="${p.id}">${promise || !editable ? "Review" : "Record evidence"}</button></section>`,
        )
        .join("") +
      errors(),
    (active.imported ? button("revise", "Start new revision", "primary") : "") +
      (blocked
        ? button("resolveBlock", next.label, "primary")
        : rows.length && editable && due
          ? button(
              "requestBatch",
              promise
                ? "Request signatures"
                : gaps
                  ? "Save & request signatures"
                  : "Request signatures",
              "primary",
            )
          : pending
            ? button("openSigning", "Review pending signatures", "primary")
            : ""),
  );
  if ($("revise")) $("revise").onclick = revisionForm;
  if ($("resolveBlock")) $("resolveBlock").onclick = doNext;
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
  if ($("requestBatch"))
    $("requestBatch").onclick = () => {
      if (gaps) {
        const entries = rows
          .filter((p) => !p.note)
          .map((p) => ({
            id: p.id,
            outcome: $("outcome" + p.id).value,
            note: $("note" + p.id).value,
          }));
        const missing = entries.find((e) => !e.note.trim() || !e.outcome);
        if (missing) {
          $("error").textContent = "Choose an outcome and add evidence for " + missing.id + ".";
          $(missing.outcome ? "note" + missing.id : "outcome" + missing.id).focus();
          return;
        }
        return dispatch({ kind: "report", phase, entries, accept: true });
      }
      return dispatch({ kind: "request", phase, accept: true });
    };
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
async function signLocal(item, decision, key) {
  const payload = item.signedPayload || item.payload;
  const signedAt = new Date().toISOString();
  const sig = await crypto.subtle.sign(
    "Ed25519",
    key,
    new TextEncoder().encode(payload + "\n" + decision + "\n" + signedAt),
  );
  return {
    signedAt,
    id: item.id,
    name: JSON.parse(payload).signer,
    kind: item.kind,
    decision,
    signature: Array.from(new Uint8Array(sig), (x) => x.toString(16).padStart(2, "0")).join(""),
  };
}
function pendingPeople(pending) {
  const groups = new Map();
  for (const { name, id, payload } of pending) {
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push({ id, at: JSON.parse(payload).request.at });
  }
  return (
    '<section id="pendingPeople"><h2>Waiting for ' +
    (groups.size === 1 ? escape(pending[0].name) : quantity(groups.size, "person")) +
    " to sign</h2><p>You have nothing to sign here. Copy a message into Slack, or ask your agent to send it." +
    (location.hostname === "127.0.0.1" ? " The link only opens on this computer." : "") +
    "</p>" +
    [...groups]
      .sort(([a], [b]) => titleOrder.compare(a, b))
      .map(
        ([name, ids]) =>
          '<div class="pending-person"><span>' +
          escape(personLabel(name)) +
          "<small>" +
          escape(ids.map((x) => x.id).join(", ")) +
          " · Requested " +
          escape(date(ids.map((x) => x.at).sort()[0])) +
          " UTC</small></span><span>" +
          quantity(ids.length, "signature") +
          "</span></div>" +
          (active.messages?.[name]
            ? '<div class="slack-message"><p>' +
              escape(active.messages[name]) +
              '</p><button data-copy class="primary">Copy Slack message</button></div>'
            : ""),
      )
      .join("") +
    "</section>"
  );
}
// Keep the assigned request intact. The administrator signs the enclosing
// record with their own key. Field order matches administrator_packet.
function administratorPacket(item, person) {
  const request = JSON.parse(item.payload);
  return JSON.stringify({
    administratorFor: request.signer,
    assignedRequest: item.payload,
    domain: request.domain,
    identityRevision: person.identityRevision || 0,
    keyid: person.keyid,
    kind: item.kind,
    promise: { id: item.id },
    signer: person.name,
    titleOfSigner: person.title,
  });
}
// A promise is stored as one signed text. Its last lines say when it is due and why it matters.
function promiseParts(text) {
  const parts = { steps: [], when: "", why: "" };
  for (const line of (text || "").split("\n").map((x) => x.trim())) {
    const label = line.match(/^(When|Why): (.+)$/);
    if (label) parts[label[1].toLowerCase()] = label[2];
    else if (line) parts.steps.push(line);
  }
  return parts;
}
const promiseText = (steps, when, why) =>
  [steps.trim(), when?.trim() && "When: " + when.trim(), why?.trim() && "Why: " + why.trim()]
    .filter(Boolean)
    .join("\n");
const promiseName = (p) => p.summary || promiseParts(p.text).steps[0] || p.text;
const proofNeeded = (p) =>
  p.phase === "approval"
    ? "Signing this promise is the proof."
    : !p.need || ["Signed result", "Signed evidence"].includes(p.need)
      ? "Say what happened, then sign it."
      : describe(p.need);
const dueTimes = {
  approval: "Before the run.",
  before: "Before the run.",
  post: "During the run. Proof is due after it ends.",
};
function promiseFields(p, title = true) {
  const { steps, when, why } = promiseParts(describe(p.text));
  const field = (name, html) => "<dt>" + name + "</dt><dd>" + html + "</dd>";
  return (
    '<dl class="promise-fields">' +
    (title
      ? field(
          "Do",
          steps.length > 1
            ? "<ul>" + steps.map((x) => "<li>" + escape(x) + "</li>").join("") + "</ul>"
            : escape(steps[0]),
        )
      : "") +
    field("Proof", escape(proofNeeded(p))) +
    field("When", escape(when || dueTimes[p.phase])) +
    (why ? field("Why", escape(why)) : "") +
    "</dl>"
  );
}
function promiseCard(p, heading, context = "", before = "") {
  return (
    '<section class="review-card">' +
    before +
    "<h2>" +
    escape(heading || describe(promiseParts(p.text).steps.join(" "))) +
    "</h2>" +
    promiseFields(p, Boolean(heading)) +
    context +
    (sourceText(p) || sub("No source passage linked.")) +
    "</section>"
  );
}
function fitSource() {
  // Show the source in place when it fits, otherwise keep an excerpt visible.
  const source = drawer.querySelector(".review-card .source");
  if (source) {
    source.open = true;
    const body = drawer.querySelector(".panelbody");
    if (source.getBoundingClientRect().bottom > body.getBoundingClientRect().bottom - 60) {
      source.open = false;
      const excerpt = source.querySelector("blockquote").textContent.trim();
      const brief = document.createElement("p");
      brief.className = "source-preview";
      brief.textContent =
        excerpt.length > 185 ? excerpt.slice(0, 182).replace(/\s+\S*$/, "") + "…" : excerpt;
      source.after(brief);
    }
  }
}
function decisions(kind, rows, session, cover, fromRow = false) {
  const pending = rows.flatMap((p) =>
    p.signers
      .filter((s) => s.packets?.[kind])
      .map((s) => ({ id: p.id, name: s.name, kind, payload: s.packets[kind] })),
  );
  const me = [...demoPeople, ...directoryUsers].find(
    (p) => p.name === operator && ["Approved", "Demo"].includes(p.status),
  );
  const admin = administrator && me;
  const offerAdmin =
    !administrator &&
    me &&
    pending.some((x) => x.name !== operator && (!me.demo || fakePerson(x.name)));
  const canCover = (x) =>
    admin &&
    x.name !== operator &&
    (!admin.demo || fakePerson(x.name)) &&
    admin.keyid !== JSON.parse(x.payload).keyid;
  const items = cover
    ? [{ ...cover, signedPayload: administratorPacket(cover, admin) }]
    : pending.filter((x) => x.name === operator);
  const noun = kind === "promise" ? "promise" : kind === "delete" ? "deletion" : "evidence item";
  if (!session && !pending.length) {
    panel(
      "Signature requests",
      "<p>No pending decisions with an approved key. Check for missing keys or declined requests.</p>",
      button("goChecks", "Check details"),
    );
    $("goChecks").onclick = checks;
    return;
  }
  const review = session || {
    fromRow,
    ids: rows.map((p) => p.id),
    list: items.map((x) => x.payload),
    cursor: 0,
    choices: new Map(),
  };
  const total = review.list.length;
  const current = items.find((x) => x.payload === review.list[review.cursor]);
  // The gateway on this computer makes and holds the keys, so nobody chooses a file.
  const automatic = fakePerson(operator)?.automatic || keysHere;
  const keyMissing = automatic && !fakePerson(operator)?.automatic && !localKey;
  const selectedKey = () =>
    teamKey &&
    teamKey.name === operator &&
    items.every((x) => JSON.parse(x.signedPayload || x.payload).keyid === teamKey.id);
  const d = current && JSON.parse(current.payload);
  const row = current && active.rows.find((p) => p.id === current.id);
  const signed = [...review.choices.values()].filter((v) => v === "approve").length;
  const declined = [...review.choices.values()].filter((v) => v === "decline").length;
  const finished = total > 0 && !current;
  const summary = signed + " of " + quantity(total, noun) + " signed";
  const next = finished && !items.length ? nextTask(active) : null;
  const title = cover
    ? "Sign for " + cover.name
    : current
      ? (kind === "evidence" ? "Evidence" : noun[0].toUpperCase() + noun.slice(1)) +
        // Opened from the list, the arrows already show the place in the list.
        (review.fromRow ? "" : " " + (review.cursor + 1) + " of " + total)
      : finished
        ? "Review summary"
        : "Pending signatures";
  const list = review.list
    .map((payload, i) => {
      const promise = JSON.parse(payload).promise;
      const title = active.rows.find((p) => p.id === promise.id)?.summary;
      const text = promise.id + " · " + displayText(promiseName({ ...promise, summary: title }));
      const choice = review.choices.get(payload);

      return choice && choice !== "skip"
        ? "<p>" + escape(text) + " · " + (choice === "approve" ? "Signed" : "Declined") + "</p>"
        : '<button data-review="' +
            i +
            '">' +
            escape(text) +
            (choice ? " · Skipped" : "") +
            "</button>";
    })
    .join("");
  const offline = pending.some((x) => !fakePerson(x.name)?.automatic);
  panel(
    current ? title + " · " + current.id : title,
    (current
      ? promiseCard(
          d.promise,
          row?.summary,
          kind === "evidence"
            ? "<h3>Evidence to sign</h3><p><strong>" +
                escape(d.outcome) +
                "</strong> · " +
                escape(describe(d.note)) +
                "</p>" +
                (d.runRecord ? sub(d.runRecord.reference) : "")
            : "",
          (cover
            ? sub(operator + ", as Administrator, will sign for " + personLabel(cover.name) + ".")
            : "") +
            (kind === "delete"
              ? "<h3>Delete this promise?</h3><p>" + escape(describe(d.request.reason)) + "</p>"
              : ""),
        ) +
        (!automatic
          ? '<input id="localKey" type="file" aria-label="AsExec private key" hidden><p id="keyStatus">' +
            (selectedKey()
              ? "Key ready for this tab"
              : "Choose your private key to sign on this device.") +
            "</p>"
          : keyMissing
            ? "<p>Your signing key is not on this computer. Make a new one to sign here. Signatures from your old key stop counting.</p>"
            : "") +
        '<details id="reviewDetails"><summary>More details</summary>' +
        sub("Signing as " + personLabel(operator)) +
        sub(active.title + " · v" + active.version + " · " + phases[d.promise.phase]) +
        (d.signer !== (cover?.name || operator)
          ? sub("Fictional names shown. Exact request contains the original wording.")
          : "") +
        when("Requested", d.request.actor, d.request.at) +
        jsonBlock("Exact request", d) +
        (review.fromRow ? recordDetails(row) : "") +
        (cover
          ? jsonBlock("Administrator signature details", JSON.parse(current.signedPayload))
          : "")
      : finished
        ? '<section id="reviewSummary"><h2>' +
          summary +
          "</h2><p>" +
          declined +
          " declined · " +
          items.length +
          " left for you</p></section>" +
          (next ? guidance(next) : "")
        : pendingPeople(pending)) +
      (total > 1
        ? '<details class="review-list"><summary>View all ' +
          total +
          " of yours</summary>" +
          list +
          "</details>"
        : "") +
      (offerAdmin && !current
        ? '<section id="offerAdmin"><p>Signing for someone else? Turn on Administrator mode. You sign with your own key, and the history shows you signed for them.</p>' +
          button("turnOnAdmin", "Turn on Administrator mode") +
          "</section>"
        : "") +
      (administrator && !cover && pending.some((x) => x.name !== operator)
        ? sub(
            !admin
              ? "To sign for someone, choose your approved profile in People & keys."
              : admin.demo && !pending.some(canCover)
                ? "A fake administrator can only cover fake signers."
                : "To sign for someone, select their request below.",
          )
        : "") +
      (pending.length && !cover
        ? '<details id="allPending" ' +
          (!current && !finished ? "open" : "") +
          "><summary>All pending requests (" +
          pending.length +
          ")</summary>" +
          pending
            .map((x, i) => {
              const packet = JSON.parse(x.payload);
              return (
                "<section><h3>" +
                escape(x.id + " · " + personLabel(x.name)) +
                "</h3>" +
                promiseFields(packet.promise) +
                when("Requested", packet.request.actor, packet.request.at) +
                (kind === "evidence"
                  ? "<p>" + escape(packet.outcome + " · " + describe(packet.note)) + "</p>"
                  : kind === "delete"
                    ? "<p>" + escape(describe(packet.request.reason)) + "</p>"
                    : "") +
                jsonBlock("Exact request", packet) +
                (canCover(x)
                  ? '<button data-cover="' + i + '">Sign for ' + escape(x.name) + "</button>"
                  : "") +
                (fakePerson(x.name)?.automatic
                  ? ""
                  : '<button data-download="' + i + '">Download request</button>') +
                "</section>"
              );
            })
            .join("") +
          "</details>"
        : "") +
      (offline && !cover
        ? '<details id="offline"><summary>Import signed decisions</summary><p>Download requests above for offline signing. Import only signed decision files.</p><label for="receipt">Signed decision files</label><input id="receipt" type="file" multiple accept=".json">' +
          button("submitDecisions", "Verify & submit") +
          "</details>"
        : "") +
      (current ? "</details>" : "") +
      errors(),
    current
      ? editControls(row, review.fromRow) +
          (kind === "evidence" ? button("result", "Edit evidence") : "") +
          (cover ? button("backPending", "Back") : button("skipOne", "Skip")) +
          (automatic ? "" : button("chooseKey", "Choose private key")) +
          (cover || keyMissing ? "" : button("declineOne", "Decline", "danger")) +
          (keyMissing
            ? button("makeKey", "Make my key", "primary")
            : button(
                "approveOne",
                cover ? "Approve & sign for " + cover.name : "Approve & sign",
                "primary",
              ))
      : !finished
        ? ""
        : finished && items.length
          ? button("reviewRemaining", "Review remaining", "primary")
          : next
            ? button("continueTask", next.label, "primary")
            : "",
    !current,
  );
  drawer
    .querySelectorAll("[data-cover]")
    .forEach(
      (b) => (b.onclick = () => decisions(kind, rows, null, pending[Number(b.dataset.cover)])),
    );
  if ($("backPending")) $("backPending").onclick = () => decisions(kind, rows);
  if (current && review.fromRow && !cover) walk(current.id);
  fitSource();
  const scoped = () => active.rows.filter((p) => review.ids.includes(p.id));
  if (current) bindRecord(row, () => decisions(kind, scoped(), review, cover));
  function show(i) {
    review.cursor = i;
    decisions(kind, scoped(), review);
  }
  drawer
    .querySelectorAll("[data-review]")
    .forEach((b) => (b.onclick = () => show(+b.dataset.review)));
  if ($("continueTask")) $("continueTask").onclick = doNext;
  if ($("turnOnAdmin"))
    $("turnOnAdmin").onclick = async () => {
      const ids = rows.map((p) => p.id);
      if (await switchOperator(operator, true))
        decisions(kind, active.rows.filter((p) => ids.includes(p.id)));
    };
  for (const copy of drawer.querySelectorAll("[data-copy]"))
    copy.onclick = async () => {
      const text = copy.previousElementSibling;
      try {
        await navigator.clipboard.writeText(text.textContent);
        copy.textContent = "Copied ✓";
      } catch {
        getSelection().selectAllChildren(text);
        copy.textContent = "Selected. Press ⌘C or Ctrl+C";
      }
    };
  if ($("reviewRemaining")) $("reviewRemaining").onclick = () => decisions(kind, scoped());
  if (current) {
    function advance(choice) {
      review.choices.set(current.payload, choice);
      const waiting = (_, i) => !review.choices.has(review.list[i]);
      const next = review.list.findIndex((x, i) => i > review.cursor && waiting(x, i));
      const cursor = next < 0 ? review.list.findIndex(waiting) : next;
      if (cursor < 0 && [...review.choices.values()].every((v) => v === "approve")) {
        // A successful last signature returns to the live register or opens
        // the next evidence form. Never record a run or another decision here.
        const task = nextTask(active);
        if (task.step === 4 || (task.step === 7 && active.runRecord)) return doNext();
        return;
      }
      show(cursor);
    }
    if ($("skipOne")) $("skipOne").onclick = () => advance("skip");
    const submit = async (decision) => {
      const origin = $("approveOne");
      try {
        if (!automatic && !selectedKey()) throw Error("Choose your matching private key first.");
        const action = automatic
          ? {
              [localKey ? "localChoice" : "fakeChoice"]: {
                ...current,
                payload: current.signedPayload || current.payload,
                decision,
              },
            }
          : { decisions: [await signLocal(current, decision, teamKey.key)] };
        if (cover) action.forSigner = d.signer;
        if (!origin.isConnected || !drawer.open) return;
        await dispatch({ kind: "decide", ...action }, () => advance(decision));
      } catch (e) {
        fail(e);
      }
    };
    if ($("approveOne")) $("approveOne").onclick = () => submit("approve");
    if ($("makeKey"))
      $("makeKey").onclick = async () => {
        const me = directoryUsers.find((p) => p.name === operator);
        try {
          if (!me) throw Error("Add yourself in People & keys first.");
          await replaceKeyHere(me);
          drawer.close();
          // The requests now name the new key.
          openRun(active.id);
          toast("Your key is ready. Click the blue button to sign.");
        } catch (e) {
          fail(e);
        }
      };
    if ($("declineOne")) $("declineOne").onclick = () => submit("decline");
  }
  if (current && !automatic) {
    const input = $("localKey");
    const choose = $("chooseKey");
    choose.onclick = () => input.click();
    function showKeyAction() {
      const ready = Boolean(selectedKey());
      $("approveOne").hidden = !ready;
      if ($("declineOne")) $("declineOne").hidden = !ready;
      $("approveOne").classList.toggle("primary", ready);
      choose.classList.toggle("primary", !ready);
      choose.textContent = ready ? "Change key" : "Choose private key";
      setPanelKeys();
    }
    showKeyAction();
    input.onchange = async () => {
      const file = input.files[0];
      teamKey = null;
      showKeyAction();
      $("keyStatus").textContent = "No key loaded";
      if (!file) return;
      try {
        if (file.size > 4096) throw Error("Choose your AsExec private key file.");
        const data = JSON.parse(await file.text());
        const pub = await publicFile(data.public_key);
        if (
          data.alg !== "ed25519" ||
          !items.every(
            (item) => JSON.parse(item.signedPayload || item.payload).keyid === pub.keyid,
          ) ||
          !/^[a-f0-9]{64}$/.test(data.private_key)
        )
          throw Error("This key does not match your assigned public key.");
        const key = await crypto.subtle.importKey(
          "pkcs8",
          binaryHex("302e020100300506032b657004220420" + data.private_key),
          "Ed25519",
          false,
          ["sign"],
        );
        const publicKey = await crypto.subtle.importKey(
          "raw",
          binaryHex(pub.public_key),
          "Ed25519",
          false,
          ["verify"],
        );
        const challenge = crypto.getRandomValues(new Uint8Array(32));
        if (
          !(await crypto.subtle.verify(
            "Ed25519",
            publicKey,
            await crypto.subtle.sign("Ed25519", key, challenge),
            challenge,
          ))
        )
          throw Error("Key verification failed.");
        if (!drawer.open || !input.isConnected || file !== input.files[0]) return;
        teamKey = { key, name: operator, id: pub.keyid };
        showKeyAction();
        $("keyStatus").textContent = "Key ready for this tab";
        $("error").textContent = "";
        noteInteraction("Verified local signing key · " + pub.keyid);
      } catch (err) {
        if (input.isConnected && file === input.files[0]) {
          $("keyStatus").textContent = "No key loaded";
          $("error").textContent =
            err instanceof SyntaxError ? "Choose an AsExec JSON key." : err.message;
          noteInteraction("Rejected local signing key");
        }
      } finally {
        if (file === input.files[0]) input.value = "";
      }
    };
  }

  drawer
    .querySelectorAll("[data-download]")
    .forEach(
      (b) =>
        (b.onclick = () =>
          exportJson("request", { payload: pending[b.dataset.download].payload })),
    );
  if ($("submitDecisions"))
    $("submitDecisions").onclick = async () => {
      const origin = $("submitDecisions");
      try {
        const decisions = [];
        for (const file of $("receipt").files) {
          const { name, id, decision, kind, signature, signedAt } = JSON.parse(await file.text());
          if (
            !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}(?:Z|\+00:00)$/.test(signedAt) ||
            !pending.some(
              (x) => JSON.parse(x.payload).signer === name && x.id === id && x.kind === kind,
            ) ||
            !/^([0-9a-f]{128})$/.test(signature) ||
            !["approve", "decline"].includes(decision)
          )
            throw Error("Choose only signed decisions for these requests.");
          decisions.push({ name, id, decision, kind, signature, signedAt });
        }
        if (!decisions.length) throw Error("Choose at least one decision.");
        if (!origin.isConnected || !drawer.open) return;
        await dispatch({ kind: "decide", decisions });
      } catch (e) {
        fail(e);
      }
    };
}
if (managed)
  setInterval(async () => {
    if (busy || (!teamGateway && drawer.open) || document.hidden) return;
    try {
      const data = await api(null, "/status");
      $("mode").textContent = data.offline ? "Agent offline · saved view" : "";
      syncState(!data.offline);
      if (
        teamGateway &&
        drawer.open &&
        !busy &&
        !data.offline &&
        data.revision > boardRevision &&
        !$("workspaceChanged")
      ) {
        const notice = document.createElement("div");
        notice.id = "workspaceChanged";
        notice.className = "agent-progress";
        notice.setAttribute("role", "status");
        notice.textContent =
          "The workspace changed. Copy any draft you want to keep, then close this window to see updates.";
        drawer.querySelector(".panelhead").after(notice);
      }
      const typing = document.activeElement?.matches("input,select");
      if (teamGateway && !data.offline && !busy && !drawer.open && !typing) {
        await syncImports(data.imports);
        if (drawer.open) return;
      }
      if (
        (data.revision !== boardRevision || !main.querySelector("table, #retryImport")) &&
        !busy &&
        !drawer.open
      ) {
        const search = $("search")?.value,
          previous = filter,
          scope = $("scope")?.value;
        if (document.activeElement?.matches("input,select")) return;
        await refresh();
        if (active) main.querySelector('[data-filter="' + previous + '"]')?.onclick();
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
  tokens(
    id,
    [...new Set(values.filter(Boolean))].map((value) => [value, ""]),
    null,
  );
}
// C2 is a section the plan numbered itself. L68 is simply line 68 of the plan.
const passageName = (key) => key.replace(/^L(?=\d+$)/, "Line ");
function sourceText(p, expanded = false) {
  if (!p.clauses?.length) return "";
  const text = (key) => active.sources?.[key]?.trim();
  // A cited line that is already inside a cited section adds nothing.
  const clauses = p.clauses.filter(
    (key) =>
      !/^L\d+$/.test(key) ||
      !text(key) ||
      !p.clauses.some((other) => /^C\d+$/.test(other) && text(other)?.includes(text(key))),
  );
  const passages = clauses
    .map((key) => {
      const value = Object.hasOwn(active.sources || {}, key)
        ? active.sources[key]
        : "Passage unavailable for this label.";
      return (
        '<div class="passage"><b>' +
        escape(passageName(key)) +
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
    escape(clauses.map(passageName).join(", ")) +
    "</summary>" +
    passages +
    "</details>"
  );
}
function tokens(id, items, delimiter) {
  const field = $(id);
  if (
    !field ||
    field.readOnly ||
    field.hasAttribute("aria-controls") ||
    (!items.length && !delimiter)
  )
    return;
  const frame = document.createElement("div");
  frame.className = "picker";
  field.before(frame);
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "picker-toggle";
  toggle.id = id + "-toggle";
  toggle.textContent = "▾";
  toggle.title = "Show choices (↓ in the field)";
  toggle.setAttribute(
    "aria-label",
    "Show choices for " +
      (field.labels?.[0]?.textContent || field.getAttribute("aria-label") || id),
  );
  frame.append(field, toggle);
  const menu = document.createElement("div");
  menu.className = "suggestions";
  menu.id = id + "-list";
  menu.hidden = true;
  menu.setAttribute("role", "listbox");
  toggle.setAttribute("aria-controls", menu.id);
  frame.append(menu);
  toggle.onmousedown = (e) => e.preventDefault();
  toggle.onclick = () => {
    const open = !menu.hidden;
    field.focus();
    if (open) hide();
    else draw(true);
  };
  field.setAttribute("role", "combobox");
  field.autocomplete = "off";
  field.setAttribute("aria-autocomplete", "list");
  field.setAttribute("aria-controls", menu.id);
  let selected, matches, start, end;
  function hide() {
    toggle.setAttribute("aria-expanded", "false");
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
  function draw(all = false) {
    const value = field.value;
    const pos = field.selectionStart ?? value.length;
    const clean = delimiter === " " ? value.replace(/,/g, " ") : value;
    start = delimiter ? clean.lastIndexOf(delimiter, pos - 1) + 1 : 0;
    end = delimiter ? clean.indexOf(delimiter, pos) : value.length;
    if (end < 0) end = value.length;
    const token = value.slice(start, end).trim().toLowerCase();
    const q = all ? "" : token;
    const used = delimiter
      ? (clean.slice(0, start) + clean.slice(end))
          .toLowerCase()
          .split(delimiter)
          .map((t) => t.trim())
      : [];
    if (!all && ((!q && !delimiter) || (q && items.some(([v]) => v.toLowerCase() === q))))
      return hide();
    matches = items
      .filter(
        ([v, label]) =>
          !used.includes(v.toLowerCase()) && (v + " " + label).toLowerCase().includes(q),
      )
      .sort(
        (a, b) =>
          Number(b[0].toLowerCase().startsWith(q)) - Number(a[0].toLowerCase().startsWith(q)),
      );
    if (!matches.length) {
      if (!all) return hide();
      menu.textContent = "No more choices. You can type a new value.";
    }
    if (matches.length) {
      menu.replaceChildren();
      menu.scrollTop = 0;
    }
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
    toggle.setAttribute("aria-expanded", "true");
    if (matches.length)
      highlight(
        Math.max(
          0,
          matches.findIndex(([v]) => v.toLowerCase() === token),
        ),
      );
    const body = field.closest(".panelbody");
    if (!body) {
      menu.style.left =
        frame.getBoundingClientRect().left + menu.offsetWidth > innerWidth - 10 ? "auto" : "0px";
      menu.style.right = menu.style.left === "auto" ? "0px" : "auto";
      return;
    }
    const overflow = menu.getBoundingClientRect().bottom - body.getBoundingClientRect().bottom;
    if (overflow > 0) body.scrollTop += overflow + 6;
  }
  hide();
  field.addEventListener("input", () => draw());
  field.addEventListener("click", () => {
    if (delimiter) draw();
  });
  field.addEventListener("blur", hide);
  field.addEventListener("keydown", (e) => {
    if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
    if (menu.hidden) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        draw(true);
        if (matches.length && e.key === "ArrowUp") highlight(matches.length - 1);
      }
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      hide();
      if (!drawer.open) field.blur();
    } else if (!matches.length) {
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
  const people = [
    ...demoPeople.filter((x) => x.status !== "Revoked"),
    ...directoryUsers.filter((x) => x.status === "Approved"),
  ];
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
    $("clauses").closest(".picker").after(preview);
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

let operator = managed ? sessionStorage.getItem("asexec-operator") || "" : "";
let keysHere = false,
  localKey = false,
  switching = false;
let teamKey,
  administrator = false;
const actingAs = () => {
  const title = [...demoPeople, ...directoryUsers].find((p) => p.name === operator)?.title;
  return (
    "Acting as " +
    operator +
    (administrator ? " · Administrator" : "") +
    (title && !operator.endsWith(title) ? " · " + title : "")
  );
};
function showOperator() {
  const who = $("who");
  who.hidden = $("activity").hidden = !managed;
  if (!managed) return;
  if (teamGateway) {
    who.textContent = operator + (switching ? " · Switch" : " · Sign out");
    who.title = switching
      ? "Switch person or sign out."
      : "Authenticated team member. Sign out of this browser.";
    who.onclick = () => busy || (switching ? switchPerson() : signOut());
    $("activity").onclick = activityLog;
    return;
  }
  who.textContent = operator ? actingAs() : "Choose your name";
  who.classList.toggle("administrator", administrator);
  who.title =
    (operator ? actingAs() + " — " : "") +
    "Self-reported name for the audit record. Click to switch people.";
  who.onclick = chooseOperator;
  $("activity").onclick = activityLog;
}
async function signOut() {
  await api({}, "/logout");
  location.replace("/");
}
async function switchPerson() {
  const { people } = await api(null, "/switch");
  panel(
    "Switch person",
    "<p>Practice only. What you do next is recorded under the name you pick.</p>" +
      '<div class="switch-people">' +
      people
        .map((name) => {
          const title = [...directoryUsers, ...demoPeople].find((p) => p.name === name)?.title;
          return (
            '<button data-person="' +
            escape(name) +
            '"' +
            (name === operator ? ' disabled aria-current="true"' : "") +
            "><strong>" +
            escape(name) +
            "</strong><span>" +
            escape(name === operator ? "You are here" : title || "") +
            "</span></button>"
          );
        })
        .join("") +
      "</div>" +
      errors(),
    button("signOut", "Sign out"),
  );
  $("signOut").onclick = signOut;
  for (const b of drawer.querySelectorAll("[data-person]"))
    b.onclick = async () => {
      try {
        await api({ name: b.dataset.person }, "/switch");
        location.reload();
      } catch (e) {
        fail(e);
      }
    };
}
function chooseOperator() {
  if (busy || teamGateway) return;
  panel(
    "Who’s using this dashboard?",
    input("operator", "Your full name", operator) +
      "<p>Choose your name to see what you need to sign. Each action records your name and role.</p>" +
      (operator
        ? '<label class="adminMode"><input type="checkbox" id="adminMode" aria-describedby="roleGuide" ' +
          (administrator ? "checked" : "") +
          "> Act as Administrator</label>" +
          '<div class="role-guide" id="roleGuide"><h3>Leave this off for everyday work</h3>' +
          "<p>Anyone can add a plan, edit promises and record evidence. Signature requests are automatic.</p>" +
          "<h3>Turn it on to manage people and approvals</h3>" +
          "<p>You can add another person, approve their public key or withdraw someone else’s deletion request.</p>" +
          "<h3>Who signs?</h3><p>Normally you sign your own requests. As Administrator, choose Sign for beside a pending request. While reviewing your own work, open More details to see All pending requests. Use your own key. History shows who signed, for example “Fake Safety Reviewer, as Administrator, signed for Fake CEO.”</p></div>"
        : "") +
      errors(),
    button("identify", operator ? "Apply" : "Continue", "primary"),
  );
  tokens(
    "operator",
    [...directoryUsers, ...demoPeople].sort(comparePeople).map((p) => [p.name, p.title]),
    null,
  );
  const entry = $("operator");
  entry.addEventListener("input", () => {
    if ($("adminMode") && entry.value.trim() !== operator) $("adminMode").checked = false;
  });
  entry.autocomplete = "off";
  entry.focus();
  entry.select();
  entry.onkeydown = (e) => {
    if (!e.defaultPrevented && e.key === "Enter") {
      e.preventDefault();
      $("identify").click();
    }
  };
  $("identify").onclick = async () => {
    if (busy) return;
    const name = entry.value.trim();
    const elevated = Boolean($("adminMode")?.checked);
    if (!name || name.length > 100) {
      $("error").textContent = "Enter your name (up to 100 characters).";
      return;
    }
    await switchOperator(name, elevated);
  };
}
async function switchOperator(name, elevated) {
  busy = true;
  const stop = agentProgress({ kind: "identity" });
  try {
    await sendBoard({
      kind: "activity",
      operator: name,
      administrator: elevated,
      description:
        (operator
          ? "Switched from " + operator + (administrator ? " (Administrator)" : "")
          : "Selected name") +
        " · " +
        (elevated ? "Administrator" : "Standard"),
    });
    teamKey = null;
    if (operator !== name) promiseSorts.clear();
    operator = name;
    administrator = elevated;
    sessionStorage.setItem("asexec-operator", name);
    showOperator();
    drawer.close();
    if (active) detail();
    else if (showingPeople()) showPeople(directoryUsers);
    else portfolio();
    return true;
  } catch (e) {
    fail(e);
  } finally {
    stop();
    busy = false;
  }
}
function activityLabel(e, r = active) {
  const name = displayActor(e.actor, r) || "Unknown";
  return (
    (e.automatic ? "Agent · initiated by " : "") +
    name +
    (e.administrator ? " · Administrator" : "") +
    (e.identitySource ? " (" + e.identitySource + ")" : "") +
    (e.verifiedSigner ? " · signature verified for " + displayActor(e.verifiedSigner, r) : "")
  );
}
async function activityLog() {
  panel("Workspace activity", "<p>Loading recent actions…</p>" + errors());
  try {
    const v = await api(null, "/board");
    if (!drawer.open || $("panelTitle").textContent !== "Workspace activity") return;
    const names = new Map(v.runs.map((r) => [r.id, r.title]));
    const registers = new Map(v.runs.map((r) => [r.id, r]));
    const forEvent = (e) => registers.get(e.run) || null;
    const entries = [...v.activity].reverse();
    const drive = v.archive;
    const archive = drive
      ? "<section><h3>Google Drive · " +
        (drive.error
          ? "Sync failed · retry pending"
          : drive.pending
            ? "New activity pending"
            : "Backup verified") +
        "</h3>" +
        (drive.at
          ? "<p>Last verified " +
            escape(stamp(drive.at)) +
            " · register revision " +
            drive.revision +
            "</p>"
          : "") +
        '<a target="_blank" rel="noreferrer" href="https://drive.google.com/drive/folders/' +
        encodeURIComponent(drive.folder) +
        '">Open private audit folder ↗</a></section>'
      : teamGateway
        ? "<p>Team history is saved in the shared register.</p>"
        : "<p>Local history only. Google Drive backup is not configured.</p>";
    panel(
      "Workspace activity",
      archive +
        input("auditSearch", "Search people, actions or experiments") +
        (teamGateway
          ? "<p>Times are UTC. Open a record to see the authenticated account and channel.</p>"
          : "<p>Times are UTC. Names are self-reported unless backed by a verified signature. Open a record for its account and source.</p>") +
        "<div id='auditEntries'></div>",
      button("auditDownload", "Export activity"),
    );
    const draw = () => {
      const q = $("auditSearch").value.toLowerCase();
      $("auditEntries").innerHTML =
        entries
          .filter((e) =>
            (JSON.stringify(e) + activityLabel(e, forEvent(e)) + (names.get(e.run) || ""))
              .toLowerCase()
              .includes(q),
          )
          .map(
            (e) =>
              "<section><time>" +
              escape(stamp(e.at)) +
              "</time><h3>" +
              escape(displayText(e.message, forEvent(e))) +
              "</h3><p>" +
              escape(activityLabel(e, forEvent(e))) +
              "</p><small>" +
              escape(names.get(e.run) || e.channel) +
              "</small>" +
              jsonBlock("Record", e) +
              "</section>",
          )
          .join("") || "No actions found.";
    };
    choices(
      "auditSearch",
      entries.flatMap((e) => [displayActor(e.actor, forEvent(e)), e.action, names.get(e.run)]),
    );
    $("auditSearch").oninput = draw;
    draw();
    $("auditDownload").onclick = () =>
      exportJson("asexec-activity", {
        exportedAt: new Date().toISOString(),
        activity: v.activity,
        directoryHistory: v.directoryHistory,
        runs: v.runs.map((r) => ({ id: r.id, title: r.title, events: r.events })),
      });
  } catch (e) {
    fail(e);
  }
}
function noteInteraction(description, run = active?.id) {
  if (!managed || !operator || busy) return;
  api(
    {
      kind: "activity",
      administrator,
      operationId: crypto.randomUUID(),
      operator,
      run,
      description: description.slice(0, 200),
    },
    "/board",
  ).catch(() => toast("Could not log this interaction. Check your connection."));
}
if (managed) {
  document.addEventListener(
    "click",
    (e) => {
      const t = e.target.closest("button,summary,a,tr[data-id]");
      if (!t || t.disabled || t.id === "identify" || !operator) return;
      const label = t.matches("tr")
        ? "Open row " + t.dataset.id
        : (t.getAttribute("aria-label") || t.textContent).trim();
      const context = drawer.open
        ? $("panelTitle").textContent
        : showingPeople()
          ? "People"
          : active
            ? "Register"
            : "Experiments";
      noteInteraction(
        context + " · " + label + (t.dataset.open ? " " + t.dataset.open : ""),
        !active && !showingPeople() && t.matches("tr") ? t.dataset.id : active?.id,
      );
    },
    true,
  );
}
