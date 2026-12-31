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
      revise: "Checking the original document and preparing a new revision",
      identity: "Recording your name",
      addPlan: "Reading the plan and extracting promises",
      report: "Reviewing evidence and requesting signatures",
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
function completeAction(action) {
  const r = active;
  const n = action.decisions?.length;
  const label = r.sourceChanged
    ? "Source changed · review required"
    : {
        addPlan: r.rows.length + " promises extracted · ready for review",
        revise: "New revision ready for review",
        report: "Evidence recorded · signatures requested",
        document: "Plan added · ready to extract",
        extract: r.rows.length + " promises extracted · ready for review",
        request:
          action.phase === "promise" && r.publication
            ? "Requests created · saved to " + r.publication.mode
            : "Signature requests created",
        decide:
          n +
          (n === 1 ? " signature verified" : " signatures verified") +
          (r.simulationComplete
            ? " · simulation verified"
            : r.post
              ? " · post-run complete"
              : r.readyCheck && !r.runRecord
                ? " · pre-run complete"
                : ""),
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
      ["document", "addPlan"].includes(action.kind)
        ? action
        : { ...action, run: active.id, revision: active.revision },
    );
    await loadBoard();
    drawer.close();
    openRun(run);
    saved = true;
    if (active.sourceChanged || action.kind.startsWith("verify")) return checks();
    if (["extract", "addPlan", "revise"].includes(action.kind)) return reviewBatch("promise");
    if (action.kind === "beginPost" && !active.rows.some((p) => p.phase === "post"))
      return checks();
    if (action.kind === "beginPost" || action.kind === "simulate")
      return reviewBatch(action.phase || "post");
    if (["request", "report"].includes(action.kind))
      return decisions(
        action.phase === "promise" ? "promise" : "evidence",
        active.rows.filter((p) => action.phase === "promise" || p.phase === action.phase),
      );
    const p =
      action.kind === "add" ? active.rows.at(-1) : active.rows.find((x) => x.id === action.id);
    if (p) {
      markSelection(
        [...main.querySelectorAll("tr[data-id]")].findIndex((tr) => tr.dataset.id === p.id),
        true,
      );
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
      "<p>Adding a plan sends it to Codex to extract promises. When you accept the promises, the agent adds them to this Doc. If you only have view access, it creates a private copy instead.</p>" +
      errors(),
    button("cancel", "Cancel") + button("save", "Add plan", "primary"),
  );
  $("cancel").onclick = () => drawer.close();
  $("save").onclick = () =>
    dispatch({
      kind: "addPlan",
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
function revisionWarning() {
  return (
    "<p>Saving starts a new " +
    (active.demo || active.practice ? "demo" : "team") +
    " revision. The imported version stays in History with its evidence and decisions. All promises will need fresh signatures and evidence.</p>"
  );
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
function nextTask(r) {
  const open = (label, step) => ({ label, step });
  if (r.imported) return open("Start new revision", "revise");
  if (r.sourceChanged) return open("Review changed plan", 0);
  if (!r.plan) return open("Extract promises", 1);
  if (r.rows.some((p) => p.deletion)) return open("Review deletion", "delete");
  if (r.runRecord && !r.pre) return open("View blocked checks", "checks");
  const phase = r.runRecord ? "post" : !r.promisesSigned ? "promise" : "before";
  const rows = r.rows.filter((p) => phase === "promise" || p.phase === phase);
  const sign = phase === "promise" ? 3 : phase === "before" ? 5 : 8;
  const pending = rows.flatMap((p) =>
    p.signers.filter((s) => s.packets?.[phase === "promise" ? "promise" : "evidence"]),
  );
  const mine = pending.filter((s) => s.name === operator);
  if (pending.length) {
    const n = mine.length;
    return open(
      n
        ? "Sign " + n + " " + (phase === "promise" ? "promise" : "result") + (n === 1 ? "" : "s")
        : "View " + pending.length + " pending signature" + (pending.length === 1 ? "" : "s"),
      sign,
    );
  }
  if (!r.promisesSigned)
    return open("Review " + r.rows.length + (r.rows.length === 1 ? " promise" : " promises"), 2);
  if (!r.runRecord && r.pre)
    return r.readyCheck
      ? open(r.demo ? "Simulate run" : "Record run finished", 7)
      : open("Check readiness", 6);
  if (r.post || r.simulationComplete) return open("View verified results", "checks");
  const gaps = rows.filter((p) => !p.note).length;
  return open(
    gaps ? "Add " + gaps + " missing result" + (gaps === 1 ? "" : "s") : "Review evidence",
    phase === "before" ? 4 : 7,
  );
}
function workflowBar(r) {
  const next = nextTask(r);
  const phase = r.imported || r.runRecord ? 2 : r.rows.some((p) => p.promiseRequest) ? 1 : 0;
  const stages = [
    [
      "Review plan",
      "Review the source, promises and required signers before you approve and request signatures.",
    ],
    [
      "Before run",
      "Collect promise signatures and required evidence. Readiness is checked automatically.",
    ],
    [
      "After run",
      "Record when the run finished and collect signed results. Completion is checked automatically.",
    ],
  ];
  return (
    '<nav class="workflow" aria-label="Experiment workflow">' +
    stages
      .map(
        ([label, tip], i) =>
          '<button data-stage="' +
          i +
          '" class="' +
          (phase === i ? "next" : "") +
          '" title="' +
          tip +
          '"><b>' +
          (i < phase ? "✓" : i + 1) +
          "</b>" +
          label +
          "</button>",
      )
      .join("") +
    '<button class="primary" id="nextTask" title="Next action for this experiment">' +
    escape(next.label) +
    "</button>" +
    '<button id="allTools" title="Plan, manual checks and other actions">More</button></nav>'
  );
}
function doNext() {
  const next = nextTask(active);
  if (next.step === "revise") return revisionForm();
  if (next.step === "checks") return checks();
  if (next.step === "delete") return inspect(active.rows.find((p) => p.deletion));
  workflowStep(next.step);
}
function stageOpen(i) {
  if (active.imported) return reviewBatch(["promise", "before", "post"][i]);
  if (i === 0) return workflowStep(active.plan ? 2 : 1);
  if (i === 1) {
    if (!active.promisesSigned) return doNext();
    return active.pre ? checks() : doNext();
  }
  if (!active.runRecord) return workflowStep(7);
  return doNext();
}
function moreTools() {
  const recorded = [
    "Plan",
    "Review saved promises",
    "Review assignments",
    "Promise decisions",
    "Pre-run evidence",
    "Pre-run decisions",
    "Pre-run checks",
    "Post-run evidence",
    "Post-run decisions",
    "Post-run checks",
  ];
  panel(
    "All actions",
    (active.imported
      ? "<p>View the saved register. Start a new revision to change promises or request signatures.</p>"
      : "") +
      workflow
        .map(
          ([label, desc], i) =>
            '<section><button data-step="' +
            i +
            '">' +
            escape(active.imported ? recorded[i] : label) +
            "</button><p>" +
            (active.imported ? "" : escape(desc)) +
            "</p></section>",
        )
        .join(""),
  );
  drawer
    .querySelectorAll("[data-step]")
    .forEach((b) => (b.onclick = () => workflowStep(+b.dataset.step)));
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
  if (r.imported) {
    if (i === 6 || i === 9) return checks();
    return reviewBatch(i <= 3 ? "promise" : i <= 5 ? "before" : "post");
  }
  if (i === 1 || !r.plan) {
    if (r.plan) return reviewBatch("promise");
    panel(
      "Extract promises",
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
            : "Complete the pre-run checks first.") +
          "</p>",
        button("goChecks", "Check details"),
      );
      $("goChecks").onclick = checks;
      return;
    }
    if (i === 7 && !r.runRecord) {
      panel(
        "After run",
        "<p>Pre-run checks passed. Recording the run freezes the promises and pre-run evidence.</p>" +
          (r.demo
            ? "<p>Simulation only. No experiment will run. Real post-run completion stays false.</p>"
            : area("reference", "Completed external run · run ID and report reference") +
              '<label for="finished">Actual finish time · UTC</label><input type="datetime-local" step="0.001" id="finished">' +
              button("finishNow", "Use current time")) +
          errors(),
        button("beginPost", r.demo ? "Start simulation" : "Record run finished", "primary"),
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
      (active.imported
        ? "<p>Saved results from the imported register. Open a promise to inspect the decisions. Start a new revision to collect fresh signatures.</p></section>"
        : "<p>Review each item and the assigned signers before accepting.</p></section>") +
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
 ${
   !promise && editable && !p.note
     ? options("outcome" + p.id, "Outcome", [
         ["", "Choose outcome"],
         ["fulfilled", "Fulfilled"],
         ["violated", "Violated"],
         ["blocked", "Blocked"],
         ["not verified", "Not verified"],
       ]) + area("note" + p.id, "Evidence", "", 2)
     : ""
 }
 <button data-open="${p.id}">${promise || !editable ? "Review" : "Record evidence"}</button></section>`,
        )
        .join("") +
      errors(),
    (active.imported ? button("revise", "Start new revision", "primary") : "") +
      (active.demo && gaps && editable ? button("fill", "Fill simulated evidence") : "") +
      (rows.length && editable && due
        ? button(
            "requestBatch",
            promise
              ? "Approve & request"
              : gaps
                ? "Save & request signatures"
                : "Approve & request",
            "primary",
          )
        : pending
          ? button("openSigning", "Review pending signatures", "primary")
          : ""),
  );
  if ($("revise")) $("revise").onclick = revisionForm;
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
  if ($("fill"))
    $("fill").onclick = () => {
      if (rows.some((p) => !p.note && ($("note" + p.id).value || $("outcome" + p.id).value))) {
        $("error").textContent =
          "Save your evidence or clear the fields before filling simulated evidence.";
        return;
      }
      dispatch({ kind: "simulate", phase });
    };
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
  return signLocal(item, decision, key);
}
async function signLocal(item, decision, key) {
  const payload = item.payload;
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
function decisions(kind, rows, simulatedName = "") {
  const pending = rows.flatMap((p) =>
    p.signers
      .filter((s) => s.packets[kind])
      .map((s) => ({ id: p.id, name: s.name, kind, payload: s.packets[kind] })),
  );
  const demo = active.demo;
  const names = [...new Set(pending.map((x) => x.name))].sort(titleOrder.compare);
  const signer = demo && simulatedName ? simulatedName : operator;
  const items = pending.filter((x) => x.name === signer);
  const personal = items.length > 0;
  const selectedKey = () =>
    teamKey &&
    teamKey.name === operator &&
    items.every((item) => JSON.parse(item.payload).keyid === teamKey.id);
  if (!pending.length) {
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
        ? options(
            "demoSigner",
            "Demo only · play one assigned signer",
            [["", "Choose a demo signer"], ...names.map((n) => [n, personLabel(n)])],
            names.includes(signer) ? signer : "",
          )
        : "") +
      "<h3>Your requests · " +
      escape(signer) +
      " (" +
      items.length +
      ")</h3>" +
      (personal
        ? "<p>Only sign items assigned to you. Choose Approve or Decline for each one you reviewed. Skipped items stay pending.</p>"
        : "<p>No decisions are assigned to you here. You can review all pending requests below.</p>") +
      (personal && items.length < pending.length
        ? button("jumpPending", "See all " + pending.length + " requests ↓")
        : "") +
      (personal && !demo
        ? '<label for="localKey">Sign on this device · AsExec private key</label><input id="localKey" type="file"><p id="keyStatus">' +
          (selectedKey()
            ? "Key ready for this tab"
            : "Choose your key on a trusted device. Switching people or reloading clears it.") +
          "</p>"
        : "") +
      (demo && personal
        ? '<label for="kit">Demo signing kit · this tab only</label><input id="kit" type="file" accept=".json"><p id="loaded">' +
          (demoKit ? "Demo keys loaded" : "Choose asexec-demo-keys.json") +
          "</p>"
        : "") +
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
     demo || personal
       ? options("choice" + i, "Decision", [
           ["", "Skip · leave pending"],
           ["approve", "Approve"],
           ["decline", "Decline"],
         ])
       : ""
   }</section>`;
        })
        .join("") +
      '<details id="allPending"><summary>All pending requests (' +
      pending.length +
      ")</summary><p>Review only. Each signer makes their own decision.</p>" +
      pending
        .map((x, i) => {
          const d = JSON.parse(x.payload);
          return (
            "<section><h3>" +
            x.id +
            " · " +
            escape(x.name) +
            " · " +
            escape(d.titleOfSigner) +
            "</h3><p>" +
            escape(d.promise.text) +
            "</p>" +
            (kind === "evidence"
              ? "<p>" + escape(d.outcome + " · " + d.note) + "</p>"
              : kind === "delete"
                ? "<p>" + escape(d.request.reason) + "</p>"
                : "") +
            jsonBlock("Exact request", d) +
            (demo ? "" : '<button data-download="' + i + '">Download request</button>') +
            "</section>"
          );
        })
        .join("") +
      "</details>" +
      (!demo
        ? '<p>For offline signing, download a request above. Import only signed decision files. The agent verifies each assigned key.</p><label for="receipt">Signed decision files</label><input id="receipt" type="file" multiple accept=".json">'
        : "") +
      (demo && items.length > 1 && kind !== "delete"
        ? '<details id="demoTools"><summary>Demo tools</summary><p>Approve every displayed assignment for ' +
          escape(signer) +
          ' with this demo key.</p><label><input id="confirmDemo" type="checkbox"> I reviewed these ' +
          items.length +
          " items.</label>" +
          button("signAll", "Demo only · approve all for this signer") +
          "</details>"
        : "") +
      errors(),
    personal
      ? button("submitDecisions", "Sign selected", "primary")
      : demo
        ? ""
        : button("submitDecisions", "Verify & submit"),
  );
  if ($("jumpPending"))
    $("jumpPending").onclick = () => {
      $("allPending").open = true;
      $("allPending").querySelector("summary").focus({ preventScroll: true });
      $("allPending").scrollIntoView({ block: "start" });
    };
  if ($("demoSigner"))
    $("demoSigner").onchange = () => {
      const name = $("demoSigner").value;
      noteInteraction("Selected demo signer · " + (name || operator));
      decisions(kind, rows, name);
    };
  if (personal && !demo) {
    const input = $("localKey");
    input.onchange = async () => {
      const file = input.files[0];
      teamKey = null;
      if (!file) return;
      try {
        if (file.size > 4096) throw Error("Choose your AsExec private key file.");
        const data = JSON.parse(await file.text());
        const pub = await publicFile(data.public_key);
        if (
          data.alg !== "ed25519" ||
          !items.every((item) => JSON.parse(item.payload).keyid === pub.keyid) ||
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
  if (demo && personal) {
    const kit = $("kit");
    kit.onchange = async () => {
      const file = kit.files[0];
      demoKit = null;
      try {
        const data = JSON.parse(await file.text());
        if (!kit.isConnected || file !== kit.files[0]) return;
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
        if (kit.isConnected && file === kit.files[0])
          $("loaded").textContent = "Choose the matching demo kit.";
      }
    };
  } else
    drawer
      .querySelectorAll("[data-download]")
      .forEach(
        (b) =>
          (b.onclick = () =>
            exportJson("request", { payload: pending[b.dataset.download].payload })),
      );
  if ($("signAll")) $("signAll").onclick = () => submit(true);
  if ($("submitDecisions")) $("submitDecisions").onclick = () => submit(false);
  if ($("receipt") && personal)
    $("receipt").onchange = () => {
      const importing = $("receipt").files.length > 0;
      items.forEach((_, i) => ($("choice" + i).disabled = importing));
      const old = $("submitDecisions");
      const replacement = document.createElement("button");
      replacement.id = old.id;
      replacement.className = old.className;
      replacement.onclick = old.onclick;
      replacement.textContent = importing ? "Verify & submit" : "Sign selected";
      old.replaceWith(replacement);
      setPanelKeys();
    };
  async function submit(all) {
    const origin = $("submitDecisions");
    try {
      if (all && (!demo || !$("demoTools")?.open || !$("confirmDemo")?.checked))
        throw Error("Review and confirm the demo items first.");
      let decisions = [];
      if (demo || (personal && !$("receipt").files.length)) {
        if (demo && !demoKit) throw Error("Choose the demo kit first.");
        if (!demo && !selectedKey())
          throw Error("Choose the matching key on this device or import signed decisions.");
        if (all && items.some((_, i) => $("choice" + i).value))
          throw Error(
            "Use Sign selected for individual decisions, or clear the individual decisions before signing all.",
          );
        for (const [i, item] of items.entries()) {
          const choice = all ? "approve" : $("choice" + i).value;
          if (choice)
            decisions.push(
              demo ? await demoSign(item, choice) : await signLocal(item, choice, teamKey.key),
            );
        }
      } else {
        if (all) throw Error("Submit the signed files separately or clear the file selection.");
        for (const file of $("receipt").files) {
          const { name, id, decision, kind, signature, signedAt } = JSON.parse(await file.text());
          if (
            !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}(?:Z|\+00:00)$/.test(signedAt) ||
            !pending.some((x) => x.name === name && x.id === id && x.kind === kind) ||
            !/^([0-9a-f]{128})$/.test(signature) ||
            !["approve", "decline"].includes(decision)
          )
            throw Error("Choose only signed decisions for these requests.");
          decisions.push({ name, id, decision, kind, signature, signedAt });
        }
      }
      if (!decisions.length) throw Error("Choose at least one decision.");
      if (!origin.isConnected || !drawer.open) return;
      await dispatch({ kind: "decide", decisions });
    } catch (e) {
      fail(e);
    }
  }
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

let operator = managed ? sessionStorage.getItem("asexec-operator") || "" : "";
let teamKey,
  administrator = false;
const actingAs = () => "Acting as " + operator + (administrator ? " · Administrator" : "");
function showOperator() {
  const who = $("who");
  who.hidden = $("activity").hidden = !managed;
  if (!managed) return;
  who.textContent = operator ? actingAs() : "Choose your name";
  who.classList.toggle("administrator", administrator);
  who.title = "Self-reported name for the audit record. Click to switch people.";
  who.onclick = chooseOperator;
  $("activity").onclick = activityLog;
}
function chooseOperator() {
  if (busy) return;
  panel(
    "Who’s using this dashboard?",
    input("operator", "Your full name", operator) +
      "<p>Choose your name or enter it here. It stays visible in this tab. Actions are recorded under this self-reported name. Signing still requires the assigned private key.</p>" +
      '<label class="adminMode"><input type="checkbox" id="adminMode" ' +
      (administrator ? "checked" : "") +
      "> Act as Administrator</label>" +
      "<p>Private workspace owners can manage all registers, enroll people, approve keys and withdraw deletion requests. Your name and role are recorded. Only the assigned signer can sign.</p>" +
      errors(),
    button("identify", operator ? "Apply" : "Continue", "primary"),
  );
  choices(
    "operator",
    [...directoryUsers, ...demoPeople].map((p) => p.name),
  );
  const entry = $("operator");
  entry.addEventListener("input", () => {
    if (entry.value.trim() !== operator) $("adminMode").checked = false;
  });
  entry.autocomplete = "off";
  entry.focus();
  entry.select();
  entry.onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      $("identify").click();
    }
  };
  $("identify").onclick = async () => {
    if (busy) return;
    const name = entry.value.trim();
    const elevated = $("adminMode").checked;
    if (!name || name.length > 100) {
      $("error").textContent = "Enter your name (up to 100 characters).";
      return;
    }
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
      teamKey = demoKit = null;
      operator = name;
      administrator = elevated;
      sessionStorage.setItem("asexec-operator", name);
      showOperator();
      drawer.close();
      if (active) detail();
      else if (showingPeople()) showPeople(directoryUsers);
    } catch (e) {
      fail(e);
    } finally {
      stop();
      busy = false;
    }
  };
}
function activityLabel(e) {
  const name = e.actor || "Unknown";
  return (
    (e.automatic ? "Agent · initiated by " : "") +
    name +
    (e.administrator ? " · Administrator" : "") +
    (e.identitySource ? " (" + e.identitySource + ")" : "") +
    (e.verifiedSigner ? " · signature verified for " + e.verifiedSigner : "")
  );
}
async function activityLog() {
  panel("Activity", "<p>Loading recent actions…</p>" + errors());
  try {
    const v = await api(null, "/board");
    if (!drawer.open || $("panelTitle").textContent !== "Activity") return;
    const names = new Map(v.runs.map((r) => [r.id, r.title]));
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
      : "<p>Local history only. Google Drive backup is not configured.</p>";
    panel(
      "Activity",
      archive +
        input("auditSearch", "Search people, actions or experiments") +
        "<p>Times are UTC. Names are self-reported unless backed by a verified signature. Open a record for its account and source.</p><div id='auditEntries'></div>",
      button("auditDownload", "Export activity"),
    );
    const draw = () => {
      const q = $("auditSearch").value.toLowerCase();
      $("auditEntries").innerHTML =
        entries
          .filter((e) => (JSON.stringify(e) + (names.get(e.run) || "")).toLowerCase().includes(q))
          .map(
            (e) =>
              "<section><time>" +
              escape(stamp(e.at)) +
              "</time><h3>" +
              escape(e.message) +
              "</h3><p>" +
              escape(activityLabel(e)) +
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
      entries.flatMap((e) => [e.actor, e.action, names.get(e.run)]),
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
function noteInteraction(description) {
  if (!managed || !operator || busy) return;
  api(
    {
      kind: "activity",
      administrator,
      operationId: crypto.randomUUID(),
      operator,
      run: active?.id,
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
      noteInteraction(context + " · " + label + (t.dataset.open ? " " + t.dataset.open : ""));
    },
    true,
  );
}
