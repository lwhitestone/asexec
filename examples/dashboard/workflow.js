// Browser adapter for the same board transactions used by the command line.
let boardRevision = -1,
  demoKit;
async function loadBoard() {
  const data = await api(null, "/board");
  runs = data.runs;
  directoryUsers = data.people;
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
  const stop = agentProgress({ kind: "upload" });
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
      request: "Checking the source and preparing requests",
      decide: "Verifying signatures against the assigned keys",
      result: "Saving evidence",
      simulate: "Preparing simulated evidence",
      verifyPre: "Verifying pre-run checks",
      beginPost: active?.demo ? "Checking simulation prerequisites" : "Recording the completed run",
      verifyPost: "Checking post-run evidence",
      upload: "Checking the public key",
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
        document: "Document added · ready to extract",
        extract: r.rows.length + " promises extracted · ready for review",
        request: "Signature requests created",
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
    "0 · Add document",
    input("docName", "Experiment name") +
      input("docURL", "Google Docs link · first tab") +
      options("environment", "Register", [
        ["team", "Team · approved public keys"],
        ["demo", "Demo · fictional signers and simulated evidence"],
      ]) +
      "<p>Use a private copy the connected agent can read. Step 1 sends its plan to Codex. Your source document stays unchanged.</p>" +
      errors(),
    button("cancel", "Cancel") + button("save", "Add document", "primary"),
  );
  $("cancel").onclick = () => drawer.close();
  $("save").onclick = () =>
    dispatch({
      kind: "document",
      url: $("docURL").value,
      title: $("docName").value,
      demo: $("environment").value === "demo",
    });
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
      sub(
        (active.demo ? samplePeople : directoryUsers.filter((x) => x.status === "Approved"))
          .map((x) => x.name)
          .join(", ") || "Approve signer keys in People first.",
      ) +
      '<div id="requirement">' +
      input("need", "Evidence required", p?.need) +
      "</div>" +
      input("clauses", "Source labels", p?.clauses?.join(" ")) +
      (p ? area("reason", "Why is it changing?") : "") +
      "<p>Changing the register requires fresh signatures and evidence for the new version. Previous records remain in History.</p>",
    p ? "Save revision" : "Add promise",
    () => ({
      kind: p ? "edit" : "add",
      text: $("text").value,
      phase: $("phase").value,
      names: $("names").value,
      need: $("need").value,
      clauses: $("clauses").value,
      reason: $("reason")?.value,
    }),
  );
  $("phase").onchange = () => {
    $("requirement").hidden = $("phase").value === "approval";
  };
  $("phase").onchange();
}
const workflow = [
  ["Document", "View the linked plan or add a new experiment."],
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
          `<button class="${next === i ? "next" : ""}" title="${help}" data-step="${i}" aria-keyshortcuts="${i}"><b>${i}</b> ${title}</button>`,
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
      "0 · Document",
      `<section><h2>${escape(r.title)}</h2><a href="https://docs.google.com/document/d/${escape(r.doc)}/edit" rel="noreferrer" target="_blank">Open Google Doc ↗</a>${r.plan ? jsonBlock("Plan SHA-256", r.plan) : ""}</section>`,
      button("newDoc", "Add document"),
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
      rows
        .map(
          (p) => `<section><h3>${p.id} · ${phases[p.phase]}</h3><p>${escape(p.text)}</p>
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
function exportJson(name, data) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = name + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
const binaryHex = (hex) => Uint8Array.from(hex.match(/../g), (b) => parseInt(b, 16));
async function demoSign(item, decision) {
  const payload = item.payload,
    person = demoKit.keys[item.name];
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
          !samplePeople.every((p) => data.keys?.[p.name]?.public_key === p.public_key)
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
      if (data.revision !== boardRevision && !busy && !drawer.open) {
        const search = $("search")?.value,
          previous = filter,
          scope = $("scope")?.value;
        if (document.activeElement?.matches("input,select")) return;
        await refresh();
        if (active) main.querySelector('[data-filter="' + previous + '"]')?.click();
        if (scope && $("scope")) $("scope").value = scope;
        if (search || scope) {
          $("search").value = search;
          $("search").dispatchEvent(new Event("input"));
        }
      }
    } catch {
      $("mode").textContent = "Disconnected · saved view";
    }
  }, 3000);
