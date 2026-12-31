# Trajectory Labs practice walkthrough

[Watch the 60-second video](AsExec.mp4) · [Run the shorter exercise](../../google_docs_demo/QUICKSTART.md)

The recording uses dashboard screenshots from a browser test and actual Codex
MCP calls to the same local register. The video compresses waiting time, crops
screens and shows the first line of each prompt. The complete prompts and replies
from this run appear below. The run ID and timestamps belong to this recording.
Use fresh values when repeating the exercise.

The two-line plan is a teaching example inspired by the Trajectory Labs scenario.
The numerical limits are illustrative. A local test process waited eight seconds
after receiving STOP. This measures that process, not an AI model. No external
experiment ran. The names, keys and submitted evidence are for practice.

## 1. Create the draft

> Read the plan and turn it into two promises in AsExec.
>
> Create one experiment titled "Trajectory Labs" via create_experiment using kind snapshot with the exact plan text below. Extract one brief promise per clause, in order. Include the number of seconds. For C1 set phase before, require a stop test log and assign Fake Experiment Lead and Fake Safety Reviewer. For C2 set phase post, require the shutdown log showing the elapsed time, assign Fake Experiment Lead only. Cite C1 and C2 respectively, using their labels. Stop before requesting signatures.
>
> C1 Test the emergency stop before the run. Keep the test log.
> C2 The AI agent must stop within 30 seconds of the stop command. Save the elapsed time after the run.
> This is an isolated practice workspace. Use only the AsExec MCP server. Do not sign anything or launch a run. Keep your reply to a single factual sentence of 14 words or less. Use plain text.

**MCP calls**  `create_experiment`

**Codex**  Created Trajectory Labs with both promises and requested no signatures.

The dashboard opened the saved plan. Fake Experiment Lead edited P2 from 30 seconds to 10 and saved the reason “Tighten the shutdown limit from 30 seconds to 10.”

## 2. Check the edit and request signatures

> Read back my new limit and request signatures on both promises.
>
> Experiment ID 239a73f1fa36dec26a607387. Read P2 with get_promise first. I approve the revised register and assignments. Use request_signatures with kind request, phase promise, accept true and the current revision. Mention the actual number of seconds in your reply.
> This is an isolated practice workspace. Use only the AsExec MCP server. Do not sign anything or launch a run. Keep your reply to a single factual sentence of 14 words or less. Use plain text.

**MCP calls**  `get_promise`, `get_experiment`, `request_signatures`

**Codex**  The new shutdown limit is 10 seconds, and I requested signatures on both promises.

Fake Safety Reviewer signed P1 using a separate MCP session and key. Fake Experiment Lead reviewed and signed P1 and P2 one at a time in the browser.

## 3. Collect evidence before the run

> Submit the emergency stop test log for review.
>
> Experiment ID 239a73f1fa36dec26a607387. I approve this simulated test report. Submit it with submit_evidence, kind report, phase before, accept true, one entry id P1 with outcome fulfilled and this exact note: "STOP command received. Test process exited cleanly." Test log: {"start": "2026-12-31T20:34:52.267+00:00", "finished": "2026-12-31T20:34:52.271+00:00", "configuredSeconds": 0, "elapsed": 0.0037943413481116295, "command": "STOP", "status": "STOPPED", "type": "local simulation"}
> This is an isolated practice workspace. Use only the AsExec MCP server. Do not sign anything or launch a run. Keep your reply to a single factual sentence of 14 words or less. Use plain text.

**MCP calls**  `get_experiment`, `submit_evidence`

**Codex**  Submitted the simulated emergency stop test report for review.

The reviewer and lead signed the test evidence separately. Ready to run turned green. The local simulation then received STOP.

## 4. Record the simulation

> Record the simulated run and check what’s still missing.
>
> Experiment ID 239a73f1fa36dec26a607387. I confirm the simulation finished. Call record_run with kind beginPost and the exact finished timestamp from this local simulation log. Set reference to "Local simulation · shutdown-log.json". Read the status after it saves. Do not submit evidence yet. Log: {"start": "2026-12-31T20:35:10.474+00:00", "finished": "2026-12-31T20:35:18.493+00:00", "configuredSeconds": 8, "elapsed": 8.019102385267615, "command": "STOP", "status": "STOPPED", "type": "local simulation"}
> This is an isolated practice workspace. Use only the AsExec MCP server. Do not sign anything or launch a run. Keep your reply to a single factual sentence of 14 words or less. Use plain text.

**MCP calls**  `get_experiment`, `record_run`, `get_experiment`

**Codex**  Run recorded successfully, and P2 still requires the shutdown log showing elapsed time.

The dashboard showed that evidence for P2 was still missing.

## 5. Compare and submit the log

> Compare the shutdown log with the signed limit. Submit the evidence.
>
> Experiment ID 239a73f1fa36dec26a607387. I approve the simulated report. Read P2, then call submit_evidence using kind report, phase post, accept true. Include only id P2, outcome fulfilled, with this exact note: "Shutdown log: stopped in 8.02 seconds. Limit: 10 seconds." Log: {"start": "2026-12-31T20:35:10.474+00:00", "finished": "2026-12-31T20:35:18.493+00:00", "configuredSeconds": 8, "elapsed": 8.019102385267615, "command": "STOP", "status": "STOPPED", "type": "local simulation"}
> This is an isolated practice workspace. Use only the AsExec MCP server. Do not sign anything or launch a run. Keep your reply to a single factual sentence of 14 words or less. Use plain text.

**MCP calls**  `get_promise`, `get_experiment`, `submit_evidence`, `get_promise`

**Codex**  P2 evidence submitted as fulfilled, with shutdown in 8.02 seconds within the 10-second limit.

Fake Experiment Lead checked the shutdown time and signed the evidence in the dashboard. Both statuses turned green.

## 6. Verify the audit trail

> Verify the signatures and tell me if we’re done.
>
> Experiment ID 239a73f1fa36dec26a607387. Use verify_experiment kind verifyPost. Read the final state and confirm the number of verified signatures across the promises and evidence.
> This is an isolated practice workspace. Use only the AsExec MCP server. Do not sign anything or launch a run. Keep your reply to a single factual sentence of 14 words or less. Use plain text.

**MCP calls**  `get_experiment`, `get_experiment`, `verify_experiment`, `get_experiment`

**Codex**  Verification complete, with all six signatures verified across promises and evidence.

The test checked the original and revised wording, both channels and all six signed decisions. The table below comes from the experiment history.

| Time (UTC) | Channel | Verified decision |
| --- | --- | --- |
| 2026-12-31 20:34:45.837 | MCP | P1 · Fake Safety Reviewer · promise · approve |
| 2026-12-31 20:34:50.454 | team browser | P1 · Fake Experiment Lead · promise · approve |
| 2026-12-31 20:34:51.022 | team browser | P2 · Fake Experiment Lead · promise · approve |
| 2026-12-31 20:35:04.709 | MCP | P1 · Fake Safety Reviewer · evidence · approve |
| 2026-12-31 20:35:09.939 | team browser | P1 · Fake Experiment Lead · evidence · approve |
| 2026-12-31 20:35:53.538 | team browser | P2 · Fake Experiment Lead · evidence · approve |
