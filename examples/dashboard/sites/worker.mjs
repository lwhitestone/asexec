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
async function directory(env, actor, change) {
  const { results } = await env.DB.prepare(
    "SELECT owner,revision,name,title,public_key,at FROM directory_keys ORDER BY revision",
  ).all();
  if (change) {
    const entry = await registerKey(results, actor, change);
    const saved = await env.DB.prepare(
      "INSERT OR IGNORE INTO directory_keys(owner,revision,name,title,public_key,at) VALUES (?,?,?,?,?,?)",
    )
      .bind(actor, entry.revision, entry.name, entry.title, entry.public_key, entry.at)
      .run();
    ensure(saved.meta.changes === 1, "Directory changed. Refresh and check your key.");
    results.push(entry);
  }
  return respond(profiles(results, actor));
}
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const actor = request.headers.get("oai-authenticated-user-id");
    if (!actor) return respond({ error: "Sign in to view this dashboard." }, 403);
    if (request.method === "GET" && url.pathname === "/")
      return new Response(html, { headers: { ...headers, "Content-Type": "text/html; charset=UTF-8" } });
    const people = url.pathname === "/people";
    if (!people && url.pathname !== "/runs") return respond({}, 404);
    if (people && request.method === "GET") return directory(env, actor);
    if (request.method === "GET") return respond(await Promise.all(seed.map((r) => load(env, r))));
    if (
      request.method !== "POST" ||
      request.headers.get("Origin") !== url.origin ||
      request.headers.get("X-AsExec") !== "dashboard" ||
      request.headers.get("Content-Type") !== "application/json"
    )
      return respond({}, 403);
    const body = await request.text();
    if (body.length > 18000) return respond({ error: "Please shorten this entry." }, 413);
    let r, event;
    try {
      const action = JSON.parse(body);
      if (people) return await directory(env, actor, action);
      const source = seed.find((p) => p.id === action.run);
      ensure(source?.demo && source.editable, "This register is frozen.");
      r = await load(env, source);
      ensure(r.revision === action.revision, "Register changed. Refresh and review.");
      event = transition(r, action, {
        actor: request.headers.get("oai-authenticated-user-email") || actor,
        at: new Date().toISOString(),
        seq: r.serial + 1,
      });
      event.identityId = actor;
      r.revision = event.seq;
    } catch (error) {
      return respond({ error: error.message }, 409);
    }
    const saved = await env.DB.prepare(
      "INSERT OR IGNORE INTO register_audit(run,seq,event) VALUES (?,?,?)",
    )
      .bind(r.id, event.seq, JSON.stringify(event))
      .run();
    if (saved.meta.changes !== 1)
      return respond({ error: "Register changed. Refresh and review." }, 409);
    return respond(r);
  },
};
