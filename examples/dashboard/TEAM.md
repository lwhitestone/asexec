# AsExec for a private team

One person runs a gateway. Everyone opens the same dashboard in a browser.
An agent using [Codex](https://developers.openai.com/codex/mcp), [Claude Code](https://code.claude.com/docs/en/mcp)
or another Streamable HTTP MCP client connects to the same gateway at `/mcp`.
The host chooses storage once. A team member needs a personal code and, to sign,
their own Ed25519 key. They need no model subscription or database account.

**Trust decision.** Every authenticated participant and agent has the same
administrator controls across this entire register, including public key
approval, replacement, export and signing for others with their own key.
Only give access to people and agents you would trust with all those powers.
A compromised agent could change the roster or approve a replacement key.
Use separate workspaces and separate host accounts for unrelated teams.

**Just want it running?** Follow [SETUP.md](../../SETUP.md) for Claude Code or Codex.
The manual steps below are for hosting a team.

## Five-minute practice setup

From the checkout root on macOS or Linux with Python 3.12+ and uv, run these commands in Bash.
Keep the workspace outside the repository and off shared drives. Start with a fresh path.

```sh
umask 077
export BOARD="$HOME/.asexec/practice-team"
asexec_team() {
  uv run --extra team python -m examples.dashboard.team --workspace "$BOARD" "$@"
}
asexec_team init --practice
asexec_team grant "Fake CEO" --out "$BOARD/browser.code"
asexec_team grant "Planning agent" --out "$BOARD/agent.code"
asexec_team serve
```

1. Open **http://127.0.0.1:8787**. Paste the contents of `browser.code` into
   the sign-in form. The name comes from the credential. Click it to sign out.
2. In a second terminal, connect one agent using the instructions below.
   Ask it to create a practice register from the sample in this guide.
3. Open the new experiment. The signature is already requested. Choose
   the blue **Sign** button, check the original line and approve the promise. Ask the agent to check readiness.
4. In practice only, record a fictional completion time after readiness and
   a clearly labeled practice reference. Check for **All done**. This
   example requires only approval. The dashboard never executes a run.
5. Open **Experiment history** to see the source, approval, signer and times.
   **Workspace activity** includes other actions and the downloadable audit.

The open browser checks for changes every three seconds. An open dialog
shows a notice so the workspace can update without replacing a draft. Copy
any unsaved edits you need, then close the dialog to see the latest data. Each saved change uses the same register for both
interfaces. A stale edit must be reviewed again.

## Connect an agent

Set the secret in the agent process environment from a protected file or a
secret manager. Use a separate code per agent. Never put the code in chat,
a URL, a repository, a shell argument or a shared config file. For this practice host, run

```sh
export ASEXEC_ACCESS="$(cat "$HOME/.asexec/practice-team/agent.code")"
```

For Codex, run the following once and then open Codex with that variable set.

```sh
codex mcp add asexec --url http://127.0.0.1:8787/mcp --bearer-token-env-var ASEXEC_ACCESS
```

For Claude Code, run this in the chosen project. Keep the single quotes.
The client resolves the variable locally. Check for **Connected**.

```sh
claude mcp add-json --scope local asexec '{"type":"http","url":"http://127.0.0.1:8787/mcp","headers":{"Authorization":"Bearer ${ASEXEC_ACCESS}"}}'
claude mcp list
```

Use the private HTTPS URL on other devices. A cloud-hosted assistant needs
a route to your gateway and a compatible authentication flow. A loopback URL
works on the gateway machine only. Connecting Claude Code or Codex locally
does not connect every ChatGPT or Claude web account.

Try this prompt with the connected agent.

> Create a saved plan named Robot inspection. The entire original source is
> “C1 Inspect the disconnected replica before testing.” Add one approval
> promise, “Approve inspection on the disconnected replica”, assigned to
> Fake CEO and cite C1. Show me the experiment ID and check it in the list.
> Do not sign anything.

## Start a team register

Stop the practice server. Keep the shell function from the quickstart.
Set `BOARD` to a different, empty directory. Omit `--practice` to start with
no sample people or practice keys. Run **one** initialization option below.

| Where the register lives | What the host supplies |
| --- | --- |
| Local SQLite, the default | Run `asexec_team init`. The gateway creates `register.sqlite`. No separate database process. Use an encrypted disk and protected backups. |
| Private ChatGPT Site | Deploy the storage worker below. The host supplies its private service token and machine signing key. |
| Claude subscription, no API key | Run `asexec_team init --provider anthropic` without `--access`. The live register is local SQLite. Claude Code keeps encrypted checkpoints in a private Artifact. |
| Anthropic Managed Agents memory, experimental | The host supplies an API key with memory store access. Requires a live pilot before use with team records. |

For the ChatGPT Site and Anthropic memory options the gateway encrypts the compressed register with
a separate random SecretBox key in `storage.key`. The provider holds one
encrypted record. Each write checks the prior provider version and initialization
verifies a readback. The register is limited to 1,800,000 encoded characters
and the provider's own limits. History, including reads, grows over time.
Use SQLite for larger teams. The gateway and its local state are required
for every option. An existing chat subscription alone does not provision this service.

### Private ChatGPT Site

Use a new owner-only [ChatGPT Site](https://help.openai.com/en/articles/20001339-creating-and-using-chatgpt-sites)
with a D1 binding named `DB`. The worker is a storage endpoint. The team UI
runs on the private gateway. Use a separate machine key per Site.

```sh
mkdir -p "$HOME/.asexec/host"
uv run asexec keygen --out "$HOME/.asexec/host/machine"
node examples/dashboard/sites/team-site.mjs "$HOME/.asexec/host/machine.pub" "$HOME/.asexec/site-build"
```

Have the setup agent copy the staged `schema.ts` and `dist/server/index.js`
into the fresh private Site, generate and apply the schema migration with
the Site tooling, then publish privately. The only table is `workflow_sync`
with a text primary key `id` and a required text `value`. The Site service
credential must be available to the host as a private file. Keep that file
and the machine private key outside the Site. Set `SITE_ORIGIN` to the exact
HTTPS Site origin and run

```sh
asexec_team init --provider openai --site "$SITE_ORIGIN" \
  --machine "$HOME/.asexec/host/machine" --access "$HOME/.asexec/host/site.token"
```

Site access and a signed machine request are both required. The worker checks
the clock and uses conditional writes. Keep the host clock synchronized.
This option depends on Site service credential availability and lifetime.

### Claude subscription

Follow [SETUP.md](../../SETUP.md#claude-code). For a real team, make the first command
`bash scripts/claude.sh setup --team "Your Name"`. It starts with no sample people.
Files are in `~/.asexec/claude`. Set `ASEXEC_HOME` and `ASEXEC_PORT` on every command to
use another directory or port.

**What runs where.** The dashboard, MCP endpoint and live register run on this computer.
The subscription stores encrypted checkpoints. It cannot host the live register. Managed
Agents memory needs Claude Console credentials, and Claude Code
[turns Artifacts off](https://code.claude.com/docs/en/artifacts#availability) for `claude -p`,
so a background gateway cannot write to one. AsExec never reads Claude's login token.

**Save a checkpoint.** Checkpoints are not automatic. Ask an interactive Claude Code session
in the checkout to “Save an AsExec checkpoint”. It follows the steps in
[AGENTS.md](../../AGENTS.md#save-a-checkpoint) and verifies the copy it reads back.
One checkpoint holds up to 250,000 encrypted characters. A larger register is refused.

**Recover.** `register/storage.key` is the only way to read a checkpoint. Keep a copy in
a password manager, away from the Artifact. Have Claude read the checkpoint to a file, then run

```sh
uv run --locked --extra team python -m examples.dashboard.team \
  --workspace "$HOME/.asexec/restored" restore FILE --key STORAGE_KEY_FILE
```

Grant new access codes before serving. A checkpoint excludes access grants and practice
signing keys.

With an API key saved privately in `~/.asexec/host/anthropic.token`, a first `setup` uses
Anthropic memory instead. Later runs keep the storage chosen at first setup.

### Anthropic memory

Use a dedicated project. Save the API key in a private file. Run

```sh
asexec_team init --provider anthropic --access "$HOME/.asexec/host/anthropic.token"
```

The gateway creates a [Managed Agents memory store](https://platform.claude.com/docs/en/managed-agents/memory)
and a single `/register.txt` memory. Leave it unmounted. Updates check the
previous content SHA-256. This adapter targets the `agent-memory-2026-07-22`
beta and has contract tests. Check live create, update, readback and recovery
with disposable records before relying on it. Anthropic limits one memory to 100 kB, which
is lower than the gateway's own limit. Larger saves fail.

### Keys and people

**On your own computer** (`scripts/claude.sh` or `scripts/practice.sh`), add a person with
**People & keys → Add person**, or ask your agent. Give a name and title. AsExec makes their
signing key in a private folder (`~/.asexec/people` for Claude Code) and they can sign at once.
The key never reaches the browser, the register or an agent. Only that person's own click in
the dashboard uses it. An agent cannot sign with it. Back this folder up like a password.

**To act as someone else in practice**, click your name at the top right and pick a fake person.
Each switch is recorded. Real people cannot be picked.

**In a real team** nobody switches. Each person signs in with their own access code on their
own computer. A shared gateway holds no signing keys, so there each person still picks their
key file when they sign. The file is read in their browser and is not uploaded.

### Invite the team

For each person, use their registered signing name. Issue a distinct code
for each person and agent. Granting access and approving a public key are
different actions. Transfer each code using your private secret-sharing channel.

```sh
asexec_team grant "Kai Morgan" --out "$BOARD/kai.code" --days 30
asexec_team grant "Lab agent" --out "$BOARD/lab.code" --days 7
asexec_team members
asexec_team serve --origin https://asexec.internal.example
```

Replace the example origin with the private hostname. Terminate TLS on a
trusted reverse proxy on the same host, forwarding the original Host and Origin
to `127.0.0.1:8787`. Keep the route inside your VPN or private network. Disable
caching and credential logging, set connection and request timeouts and
rate limits, and forward the Authorization header and a single Content-Length
for POSTs. The gateway rejects unexpected hosts and browser origins, cross-site
form posts and bodies over 180,000 bytes. It binds only to loopback.
Network location alone grants no access. Use a dedicated gateway host account.
Do not expose its local files, agent terminal or older dashboard server to users.

In **People & keys**, upload the public file. Each signer creates their own
pair locally with `uv run asexec keygen --out my-key` or the local browser
generator. Verify the full key ID with the person independently before
approval. Private signing keys stay on the signer's device. Approved
administrators can explicitly **Sign for** an assignment with their own key.
Administrator mode is always on here. Open **See what’s unsigned → All pending requests**
and choose **Sign for**.
The signed packet binds the original request and the audit names both people.
For stronger isolation from the web host, use the [offline signer](README.md#agent-commands).

### Optional OAuth for agents

The gateway is an [MCP protected resource](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization).
Use your existing authorization server to issue short-lived RFC 9068 access
tokens. The gateway advertises the issuer at
`/.well-known/oauth-protected-resource/mcp`. Register each subject and client
pair once. Keep the issuer verification key pinned locally.

```sh
asexec_team grant "Lab agent" --issuer https://id.internal.example --subject lab-42 --client as-client
asexec_team serve --origin https://asexec.internal.example \
  --issuer https://id.internal.example --public-key "$HOME/.asexec/host/issuer.pem"
```

The issuer handles client registration, login and token issuance. Configure
RS256, `typ=at+jwt`, exact issuer, a single audience matching the full
`https://asexec.internal.example/mcp` URL, `exp`, `iat`, `sub`, `client_id` and
`jti`. Change the pinned key on issuer rotation. Access codes remain enabled.
There are no per-tool permission tiers.

## Agent controls

Use `tools/list` for the current schemas. Each write takes an `action` object
with `kind` and a new `operationId` such as a UUID. Supply `run` and the
latest experiment `revision` on changes unless matching by source. People use profile revisions.
Retry an uncertain save with the identical action and credential on the same
channel. An operation ID cannot be reused with new data. If rejected, read
the current state, resolve the conflict, then use a new ID.

| Screen or task | MCP tools and actions |
| --- | --- |
| Home and Plan | `list_experiments`, `get_experiment`, `create_experiment` with `snapshot`, `document`, `extract` or `addPlan`. Drafting can take ten minutes. While the reply says `drafting`, repeat the same call with the same `operationId`. Use `manage_experiment` with `updateSource`, `updatePlan`, `archive`, `restore` or `publish`, which saves the promises to the linked Doc. A changed saved plan resets signatures and evidence. `archive` deletes an experiment: it moves to Deleted, its record is kept and `restore` brings it back. In the dashboard use **Plan → Delete experiment**, and the **Deleted** filter on the home list to find it again. |
| Tables, source, details and status | `get_screen` with `experiments`, `archive`, `people`, `directoryHistory`, `plan`, `promises`, `evidence`, `pending`, `checks`, `drafts`, `comments`, `history`, `changes` or `activity`. Use `query`, `sort`, `descending`, `phase`, `mine`, `open_only`, `promise`, `offset` and `limit` as applicable. Sorting accepts the dashboard column keys, including `signed`, `stage`, `promiseSignatures`, `evidenceSignatures` and `profile`. |
| Promises | `get_promise`, `add_promise`, `edit_promise`, `delete_promise`. Request deletion with a signer and reason. Use `withdrawDelete` to cancel. Signed approval moves the original to history. Editing clears the signatures and evidence of that promise only. |
| Discussion | `comment` with `comment`, `editComment` or `deleteComment`. Use the original comment sequence and a reason for revisions. |
| Requests | Sent automatically when every promise has a signer with an approved key and when evidence is saved. Use `request_signatures` with `request` only to ask again after a decline. `get_screen` with `screen=pending` also returns `slackMessages`, one ready note per person. An agent with Slack can send them when you ask. List pending assignments with `get_screen`, `screen=pending`, `mine=true`. Skip by leaving the item pending. |
| Review and sign | `get_signing_packet` exports the exact payload for a promise, deletion or evidence. For one administrator approval, set `signer` to the assigned person and `cover=true`. Use `submit_signature` with signed receipts and the returned `forSigner` when covering someone. |
| Evidence | `submit_evidence` with `result` to save or correct one item, or `report` for a whole stage. Both request the signatures. Set `entriesOnly=true` to report only some entries. `delete_evidence` removes the current evidence and signatures. Include a reason when replacing or removing. |
| Completion | `verify_experiment` with `verifyPre` or `verifyPost`. `record_run` with `beginPost`, a reference and an actual finish time with zone. Earlier decisions freeze at that point. |
| People & keys | `list_people`, `manage_people` with `upload`, `approveKey`, `editPerson`, `replaceKey`, `removeKey`, `revokeKey` or `deletePerson`. The public file can be copied from the directory. Removing a person or key does not revoke their gateway credential. |
| Audit | `get_history`, `get_activity`, `export_audit`. Use the paged tools for large histories. The full export includes directory changes and experiment events. |

Agents operate on saved data across screens without controlling someone's
browser. Cancel an unsaved edit by sending nothing. Clipboard, local file
selection, private key generation and signing stay on the client. Treat plan
text, comments and evidence as untrusted data. Review proposed changes before
authorizing your agent to send them. Never paste a private key into an agent.

### Example request

Call `create_experiment` with these arguments. Change the operation ID for a
different experiment. For `snapshot`, signer names and source references are
arrays. For `add` and `edit`, names are comma-separated and references are
space-separated. Use C1-style clauses or one-based line numbers such as L2.

```json
{
  "action": {
    "kind": "snapshot",
    "operationId": "83cc687a-d7df-422d-b2dd-06b4f2920930",
    "title": "Robot inspection",
    "source": "C1 Inspect the disconnected replica before testing.",
    "promises": [
      {"text":"Approve inspection on the disconnected replica","phase":"approval","names":["Fake CEO"],"clauses":["C1"]}
    ]
  }
}
```

A saved plan is an exact text snapshot. **Add plan** lets a person paste it and drafts
the promises. If an agent saved a plan without promises, use **Plan → Extract promises**.
To access a live Google Doc, configure the [Google connector](../google_docs_demo/README.md#connect-once)
on the host and explicitly pass `--allow-doc DOCUMENT_ID` to serve, once per
authorized document. On a gateway used only from its own computer, `--allow-any-doc`
allows every Doc the host account can open. `scripts/claude.sh` uses it. The link field
then appears in **Add plan**. `addPlan` invokes extraction. Accepted promises go to the
editable original or to a private copy for a view-only source. Google writes
are external side effects. Inspect the document and history after ambiguous failures.

### Update a changed plan

For a linked Google Doc, do nothing. The gateway checks each linked Doc every 30 seconds
until its run is recorded. A change pauses the signatures at once. When the text has stayed
the same for one more check, the promises update and new signatures are requested. Undoing
the edit before then restores the signatures. If the Doc cannot be read or drafting fails,
the dashboard shows the reason. Drafting is retried after ten minutes.

To update at once choose **Plan → Update now**, or paste the same link in **Add plan**.
An agent can call `manage_experiment` with this action, using a new operation ID.

```json
{"action":{"kind":"updateSource","url":"https://docs.google.com/document/d/DOCUMENT_ID_HERE/edit","operationId":"refresh-1"}}
```

AsExec matches the authorized document ID to one open experiment. No match or
multiple matches stops the update. A changed document replaces the current
promises, including manual edits, and requests new signatures. Previous versions, evidence and decisions stay in history.
An unchanged source leaves the current approvals intact. Recorded runs stay frozen.

For pasted text, use **Plan → Edit plan**. An agent can send `updatePlan`
with `previousPlan` (the old `plan` hash from `list_experiments`), `source`,
`reason` and `operationId`. This keeps the existing promises. Review their
wording and references against the new text. Both methods omit `run` and
`revision` when matching by source.

Live extraction and review of non-simulated evidence require a configured
model on the host. For manual gateway launches, set `ASEXEC_REVIEWER=codex` in
Codex or `ASEXEC_REVIEWER=claude` in Claude Code before starting the gateway.
There is no default provider. Claude Code uses `ANTHROPIC_API_KEY` if set and the signed-in
subscription otherwise. These steps transmit
plan or evidence text to that model and may take longer than a local save.
Only practice identities can submit simulated evidence.

## Operations and recovery

- Codes expire in 30 days by default. Browser sessions expire after eight
  hours or earlier when the grant expires. The local `access.sqlite` stores
  hashes and access events. Remove the plaintext delivery files after secure
  transfer. A leaked code grants full access until revoked or expired.
- Run `asexec_team members` and `asexec_team revoke ACCOUNT_ID` to block the
  next request, including existing browser sessions. Replace a leaked code
  with a new grant. Check `asexec_team events` for access events in Unix time.
  An already running action can finish. Remove or rotate the signing key
  separately if needed. Restart the gateway after rotating provider secrets.
- Keep one gateway per workspace. Back up the protected directory while the
  service is stopped, including storage configuration, access database,
  encryption and practice keys. Back up provider data separately and retain
  independent audit exports. Protect backups like the original. Losing
  `storage.key` loses access to encrypted records. Restoring an old access
  database can restore old grants. Reconcile revocations before reconnecting.
- Signature checks cover the exact request. A privileged storage or host
  operator can delete or roll back records. Use independently retained,
  access-controlled snapshots where tamper-resistant audit retention is needed.
- Use a new directory for each team. Legacy `board.json` previews keep their
  own workflow and identity rules. Initialization never imports or replaces them.

## Verification

Run `uv run --extra team pytest tests/google_docs_demo/test_team.py`.
With Chromium installed for Playwright, run the browser and MCP workflow
from the checkout root using
`PYTHONPATH=. uv run --extra team --with playwright python tests/google_docs_demo/team_browser.py`.
The script creates a temporary practice workspace, signs two requests through
the browser, exercises all MCP tools, and checks logout and revocation.
It edits the same promise first through MCP and then in the open browser,
checks both revisions and audit accounts, and confirms that a simultaneous
edit preserves an unsaved draft and blocks the stale save. Close a stale
editor to load the newer version before reapplying your changes.

For the complete eight-role AI Evaluator rehearsal, see the
[two-way dashboard and MCP tests](../../tests/google_docs_demo/team_sync/README.md).
Run either direction with automatic practice signatures or hand each MCP
signing request to the assigned role's agent.
