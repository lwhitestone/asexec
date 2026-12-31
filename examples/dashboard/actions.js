// Shared decision rules for the private preview and the local draft journal.
// Only the caller supplies identity, sequence and time. Never infer a receipt from a request.
function ensure(ok, message) {
  if (!ok) throw new Error(message);
}
function field(value, max = 3000) {
  ensure(
    typeof value === "string" && value.trim() && value.length <= max,
    "Complete all required fields.",
  );
  return value.trim();
}
function localText(value) {
  const text = field(value);
  ensure(!/[\r\n|]/.test(text), "Use one line without a pipe.");
  return text;
}
function signatureComplete(p) {
  return p.signers.length > 0 && p.signers.every((s) => s.status === "approved");
}
function requestType(p) {
  if (p.deletion) return "";
  if (!signatureComplete(p)) return "promise";
  if (p.phase !== "approval" && p.note && p.outcome && p.signers.some((s) => !s.result))
    return "fulfillment";
  return "";
}
function auditState(r) {
  return { pre: r.pre, post: r.post };
}
function updateGates(r) {
  if (!r.demo) {
    if (r.draft || r.rows.some((p) => p.deletion)) {
      r.pre = false;
      r.post = false;
    }
    return;
  }
  r.pre =
    !!r.rows.length &&
    !r.retired &&
    r.rows.every(
      (p) =>
        !p.deletion &&
        signatureComplete(p) &&
        (p.phase !== "before" ||
          (p.outcome === "fulfilled" &&
            (p.note || !p.need || p.need === "Signed result") &&
            p.signers.every((s) => s.result === "fulfilled"))),
    );
  r.post = false;
  r.draft = !r.pre || r.rows.some((p) => p.request);
}
function applyEvent(r, event) {
  const { id, kind, before, after, at, reason, actor, message } = event;
  if (kind === "comment") {
    r.events.push(event);
    r.serial = event.seq;
    return;
  }
  if (kind === "add") r.rows.push(structuredClone(after));
  else {
    const index = r.rows.findIndex((p) => p.id === id);
    ensure(index >= 0, "Missing promise. Review the register.");
    if (after) r.rows[index] = structuredClone(after);
    else r.rows.splice(index, 1);
  }
  if (kind === "edit" || kind === "approveDelete") {
    r.history.push({
      id,
      text: before.text,
      new: after?.text ?? null,
      at,
      reason,
      original: before,
      owners: before.signers.map((s) => s.name).join(", "),
      phase: before.phase,
      need: before.need,
      actor,
    });
  }
  if (kind === "approveDelete" && !r.demo) r.retired = true;
  if (
    !r.demo &&
    (["edit", "add", "approveDelete"].includes(kind) ||
      (kind === "result" && after.phase !== "post"))
  )
    r.draft = true;
  r.events.push(event);
  r.serial = event.seq;
  updateGates(r);
}
function transition(r, input, context) {
  const { kind, id } = input;
  const { actor, at, seq } = context;
  const row = r.rows.find((p) => p.id === id);
  ensure(
    r.editable || (r.canReport && ["result", "request"].includes(kind)),
    "This run is frozen.",
  );
  ensure(kind === "add" || row, "Unknown promise.");
  const before = row ? structuredClone(row) : null;
  let p = structuredClone(before),
    reason = "",
    message = "",
    role = "",
    requestId = "",
    recordId = "";
  const ref = r.id + "-" + seq;
  if (!r.editable) ensure(row?.phase === "post", "This run is frozen.");
  if (row?.deletion)
    ensure(
      ["approveDelete", "declineDelete", "withdrawDelete"].includes(kind),
      "Resolve the deletion request first.",
    );
  switch (kind) {
    case "comment": {
      reason = field(input.note, 1500);
      message = "Added comment";
      break;
    }
    case "add": {
      const next =
        Math.max(0, ...[...r.rows, ...r.history].map((x) => Number(x.id.slice(1)) || 0)) + 1;
      const names = [
        ...new Set(
          field(input.names, 500)
            .split(",")
            .map((n) => localText(n)),
        ),
      ];
      ensure(
        names.length <= 12 && names.every((n) => n.length <= 80 && !n.includes("+")),
        "Check the signer names.",
      );
      ensure(["approval", "before", "post"].includes(input.phase), "Select a timing.");
      const clauses = r.demo ? [] : field(input.clauses, 150).split(/\s+/);
      ensure(
        clauses.every((x) => /^[LC]\d+$/.test(x)),
        "Enter source labels such as L1 or C2.",
      );
      p = {
        id: "P" + next,
        text: localText(input.text),
        phase: input.phase,
        clauses,
        need: input.phase === "approval" ? "By approval" : localText(input.need),
        note: "",
        outcome: "",
        signers: names.map((name) => ({ name, status: "pending", result: "" })),
        added: true,
      };
      message = "Added promise";
      break;
    }
    case "edit": {
      const text = localText(input.text);
      reason = field(input.reason, 500);
      ensure(text !== p.text, "Change the promise first.");
      Object.assign(p, {
        text,
        summary: "",
        edited: true,
        outcome: "",
        note: "",
        request: null,
        record: null,
        promiseRequest: null,
        fulfillmentRequest: null,
        signers: p.signers.map((s) => ({
          name: s.name,
          status: s.status === "pending" ? "pending" : "stale",
          result: "",
        })),
      });
      message = p.signers.some((s) => s.status === "stale")
        ? "Revised promise · previous signatures invalidated"
        : "Revised promise";
      break;
    }
    case "result": {
      ensure(p.phase !== "approval", "Approval only.");
      ensure(
        ["fulfilled", "violated", "blocked", "not verified"].includes(input.outcome),
        "Choose an outcome.",
      );
      const note = field(input.note, 6000);
      ensure(
        note !== p.note || input.outcome !== p.outcome,
        "Change the evidence or outcome first.",
      );
      const prior = !!p.note;
      if (prior) reason = field(input.reason, 500);
      p.note = note;
      p.outcome = input.outcome;
      p.fulfillmentRequest = null;
      recordId = ref;
      p.record = { id: ref, at, actor, outcome: p.outcome, note };
      if (p.request?.type === "fulfillment") p.request = null;
      for (const s of p.signers) {
        s.result = "";
        delete s.resultAt;
        delete s.resultBy;
        delete s.resultRequest;
      }
      message = prior ? "Revised evidence" : "Recorded evidence";
      break;
    }
    case "request": {
      const type = requestType(p);
      ensure(type && !p.request, "No new signatures due.");
      const names = p.signers
        .filter((s) => (type === "promise" ? s.status !== "approved" : !s.result))
        .map((s) => s.name);
      requestId = ref;
      recordId = p.record?.id || "";
      p.request = { id: ref, type, names, actor, at, recordId };
      p[type + "Request"] = structuredClone(p.request);
      message =
        "Requested " +
        (type === "promise" ? type : "evidence") +
        " signatures from " +
        names.join(", ");
      break;
    }
    case "sign":
    case "refuse": {
      ensure(
        r.demo && p.request && p.request.id === input.requestId,
        "Review the current request.",
      );
      const req = p.request;
      role = field(input.role, 80);
      ensure(req.names.includes(role), "Wrong reviewer.");
      requestId = req.id;
      recordId = req.recordId;
      const signer = p.signers.find((s) => s.name === role);
      const yes = kind === "sign";
      if (!yes) reason = field(input.reason, 500);
      if (req.type === "promise") {
        Object.assign(signer, { status: yes ? "approved" : "rejected", at, by: actor, requestId });
        if (signatureComplete(p)) p.edited = false;
      } else
        Object.assign(signer, {
          result: yes ? p.outcome : "",
          resultAt: at,
          resultBy: actor,
          resultRequest: req.id,
        });
      req.names = req.names.filter((n) => n !== role);
      if (!req.names.length) p.request = null;
      message =
        (yes ? "Signed " : "Declined ") +
        (req.type === "promise" ? req.type : "evidence") +
        " as " +
        role +
        " (demo)";
      break;
    }
    case "delete": {
      ensure(!p.added || r.demo, "Use a synced register for reviewer approval.");
      role = field(input.role, 80);
      ensure(
        p.signers.some((s) => s.name === role),
        "Select an assigned signer.",
      );
      reason = field(input.reason, 500);
      requestId = ref;
      p.deletion = { id: ref, role, at, actor, reason };
      message = "Requested deletion · awaiting " + role;
      break;
    }
    case "approveDelete":
    case "declineDelete":
    case "withdrawDelete": {
      const d = p.deletion;
      ensure(d && input.requestId === d.id, "Review the current deletion request.");
      const withdraw = kind === "withdrawDelete";
      if (withdraw) ensure(d.actor === actor, "Only the requester can withdraw.");
      else
        ensure(
          r.demo || (context.verifiedRole === d.role && d.actor !== actor),
          "Assigned signer approval required.",
        );
      role = withdraw ? "" : d.role;
      requestId = d.id;
      reason = d.reason;
      message =
        (withdraw
          ? "Withdrew deletion"
          : kind === "approveDelete"
            ? "Approved deletion"
            : "Declined deletion") + (role ? " · " + role + (r.demo ? " (demo)" : "") : "");
      if (kind === "approveDelete") p = null;
      else delete p.deletion;
      break;
    }
    default:
      throw Error("Unknown action.");
  }
  const pid = p?.id || id;
  const event = {
    seq,
    at,
    actor,
    kind,
    id: pid,
    run: r.id,
    version: r.version,
    role,
    reason,
    requestId,
    recordId,
    before,
    after: p,
    previousChecks: auditState(r),
    message: pid + " · " + message,
  };
  applyEvent(r, event);
  event.checks = auditState(r);
  return event;
}
if (typeof module !== "undefined") module.exports = { transition, applyEvent };
