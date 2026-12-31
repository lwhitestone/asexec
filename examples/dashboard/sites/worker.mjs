const headers = {
  "Cache-Control": "no-store",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
};
const respond = (value, status = 200) => Response.json(value, { status, headers });
async function load(env, source) {
  const r = structuredClone(source);
  const { results } = await env.DB.prepare(
    "SELECT seq,event FROM register_audit WHERE run=? ORDER BY seq",
  )
    .bind(r.id)
    .all();
  r.serial = 0;
  for (const item of results) {
    ensure(item.seq === r.serial + 1, "Incomplete history");
    const e = JSON.parse(item.event);
    ensure(e.run === r.id && e.seq === item.seq, "Unexpected record");
    applyEvent(r, e);
  }
  r.revision = r.serial;
  return r;
}
// Only the pinned outbound agent may deliver a projection. No visitor can
// impersonate it by sending a job with an administrative action.
const hex = (s) => Uint8Array.from(s.match(/../g), (p) => parseInt(p, 16));
async function meta(env) {
  const row = await env.DB.prepare("SELECT value FROM workflow_sync WHERE id='meta'").first();
  return row ? JSON.parse(row.value) : { revision: -1, at: 0 };
}
function put(env, id, value) {
  return env.DB.prepare("INSERT OR REPLACE INTO workflow_sync(id,value) VALUES (?,?)").bind(
    id,
    value,
  );
}
async function sync(request, env) {
  const raw = await request.text(),
    sig = request.headers.get("X-Board-Signature") || "";
  if (!/^[0-9a-f]{128}$/.test(sig)) return respond({}, 403);
  const key = await crypto.subtle.importKey("raw", hex(machineKey), "Ed25519", false, ["verify"]);
  if (!(await crypto.subtle.verify("Ed25519", key, hex(sig), new TextEncoder().encode(raw))))
    return respond({}, 403);
  const data = JSON.parse(raw);
  if (Math.abs(Date.now() - data.at) > 90000) return respond({}, 403);
  // Separate encrypted team registers from the private preview and its queue.
  // The signed machine request is also checked by the private Site boundary.
  if ("storage" in data) {
    if (!/^[0-9a-f]{32}$/.test(data.storage) || !Number.isSafeInteger(data.at))
      return respond({}, 400);
    const id = "team-" + data.storage;
    if (!("value" in data)) {
      const row = await env.DB.prepare("SELECT value FROM workflow_sync WHERE id=?")
        .bind(id)
        .first();
      return respond(row ? JSON.parse(row.value) : { version: null, value: null });
    }
    if (
      typeof data.value !== "string" ||
      data.value.length > 1800000 ||
      !/^[A-Za-z0-9+/]+=*$/.test(data.value)
    )
      return respond({}, 400);
    const version = crypto.randomUUID();
    const body = JSON.stringify({ version, value: data.value });
    const result =
      data.expected === null
        ? await env.DB.prepare("INSERT OR IGNORE INTO workflow_sync(id,value) VALUES (?,?)")
            .bind(id, body)
            .run()
        : await env.DB.prepare(
            "UPDATE workflow_sync SET value=? WHERE id=? AND json_extract(value,'$.version')=?",
          )
            .bind(body, id, data.expected)
            .run();
    return respond({ saved: result.meta.changes === 1 });
  }
  if (typeof storageOnly !== "undefined" && storageOnly) return respond({}, 403);
  const prev = await meta(env);
  if (data.bootstrap) {
    if (prev.revision >= 0) return respond({ error: "Already initialized" }, 409);
    const { results } = await env.DB.prepare(
      "SELECT * FROM directory_keys ORDER BY revision",
    ).all();
    return respond({ runs: await Promise.all(seed.map((r) => load(env, r))), keys: results });
  }
  if (data.inspect) {
    const view = await (await board(env, null)).json();
    return respond({
      revision: view.revision,
      offline: Date.now() - prev.at > 45000,
      runs: view.runs.map((r) => ({
        id: r.id,
        revision: r.revision,
        rows: r.rows.length,
        events: r.events.length,
      })),
    });
  }
  if (!data.owner || (prev.owner && prev.owner !== data.owner)) return respond({}, 403);
  prev.owner = data.owner;
  const writes = [];
  if (data.view) {
    if (data.revision < prev.revision) return respond({ error: "Stale workspace" }, 409);
    const chunks = data.view.match(/.{1,90000}/g);
    writes.push(env.DB.prepare("DELETE FROM workflow_sync WHERE id LIKE 'part%'"));
    chunks.forEach((s, i) => writes.push(put(env, "part" + String(i).padStart(6, "0"), s)));
    prev.revision = data.revision;
  }
  for (const [id, result] of Object.entries(data.ack || {})) {
    writes.push(
      env.DB.prepare("UPDATE workflow_jobs SET result=? WHERE id=? AND result IS NULL").bind(
        JSON.stringify(result),
        id,
      ),
    );
  }
  if (writes.length || Date.now() - prev.at > 18000) {
    prev.at = Date.now();
    writes.push(put(env, "meta", JSON.stringify(prev)));
    await env.DB.batch(writes);
  }
  // Keep a signed receive request open so new work doesn't wait for a relay timer.
  const inbox = env.DB.prepare(
    "SELECT * FROM workflow_jobs WHERE result IS NULL ORDER BY at,rowid LIMIT 6",
  );
  let { results } = await inbox.all();
  if (data.listen && !data.view && !Object.keys(data.ack || {}).length) {
    for (let i = 0; !results.length && i < 24; i++) {
      await new Promise((resolve) => setTimeout(resolve, data.active ? 40 : 210));
      ({ results } = await inbox.all());
    }
  }
  return respond({ jobs: results, revision: prev.revision });
}
async function board(env, actor, result) {
  const { results } = await env.DB.prepare(
    "SELECT value FROM workflow_sync WHERE id LIKE 'part%' ORDER BY id",
  ).all();
  if (!results.length)
    return respond({ error: "Waiting for the agent to connect. Refresh shortly." }, 503);
  const data = Uint8Array.from(atob(results.map((p) => p.value).join("")), (x) => x.charCodeAt(0));
  const view = await new Response(
    new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip")),
  ).json();
  for (const p of view.people) p.mine = p.owner === actor;
  if (result) {
    delete view.activity;
    return respond({ ...result, view });
  }
  return respond(view);
}
export default {
  async fetch(request, env) {
    const url = new URL(request.url),
      path = url.pathname;
    const actor = request.headers.get("oai-authenticated-user-id");
    if (path === "/sync" && !actor && request.method === "POST") return sync(request, env);
    if (typeof storageOnly !== "undefined" && storageOnly) return respond({}, 403);
    if (!actor) return respond({ error: "Open the private dashboard." }, 403);
    const m = await meta(env);
    if (!m.owner || actor !== m.owner)
      return respond({ error: "Only the connected workspace owner can open this register." }, 403);
    if (request.method === "GET") {
      if (path === "/")
        return new Response(html, {
          headers: { ...headers, "Content-Type": "text/html; charset=UTF-8" },
        });
      if (path === "/board") return board(env, actor);
      if (path === "/job") {
        const query = env.DB.prepare(
          "SELECT result,action FROM workflow_jobs WHERE id=? AND actor=?",
        ).bind(url.searchParams.get("id") || "", actor);
        let result = await query.first();
        for (let i = 0; result && !result.result && i < 20; i++) {
          await new Promise((resolve) => setTimeout(resolve, 40));
          result = await query.first();
        }
        if (!result) return respond({}, 404);
        if (!result.result) return respond({ done: false });
        const saved = JSON.parse(result.result);
        if (saved.error || JSON.parse(result.action).kind === "activity") return respond(saved);
        return board(env, actor, saved);
      }
      if (path === "/status") {
        return respond({ revision: m.revision, offline: Date.now() - m.at > 45000 });
      }
      return respond({}, 404);
    }
    if (
      path !== "/board" ||
      request.method !== "POST" ||
      request.headers.get("Origin") !== url.origin ||
      request.headers.get("X-AsExec") !== "dashboard" ||
      request.headers.get("Content-Type") !== "application/json"
    )
      return respond({}, 403);

    if (Date.now() - m.at > 45000)
      return respond({ error: "Agent offline. Reconnect before saving." }, 503);
    const raw = await request.text();
    if (new TextEncoder().encode(raw).length > 180000)
      return respond({ error: "Send a smaller batch." }, 413);
    let action;
    try {
      action = JSON.parse(raw);
      if (
        ![
          "revise",
          "addPlan",
          "updateSource",
          "report",
          "remind",
          "activity",
          "document",
          "extract",
          "request",
          "decide",
          "add",
          "edit",
          "comment",
          "delete",
          "withdrawDelete",
          "result",
          "verifyPre",
          "beginPost",
          "verifyPost",
          "upload",
          "approveKey",
          "editPerson",
          "replaceKey",
          "removeKey",
          "deletePerson",
        ].includes(action.kind) ||
        ((action.kind === "approveKey" || action.enroll) && action.administrator !== true) ||
        JSON.stringify(action).toLowerCase().includes("private_key")
      )
        throw Error();
    } catch {
      return respond({ error: "Unsupported action or private key." }, 400);
    }
    const job = crypto.randomUUID();
    await env.DB.prepare("INSERT INTO workflow_jobs(id,actor,at,action) VALUES (?,?,?,?)")
      .bind(job, actor, Date.now(), raw)
      .run();
    return respond({ job }, 202);
  },
};
