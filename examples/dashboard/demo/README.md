# AI Evaluator walkthrough

[Watch the 60-second video](AsExec.mp4) · [Download the subtitles](AsExec.srt) · [Try the practice exercise](../../google_docs_demo/QUICKSTART.md)

## Walkthrough script

A risk plan tells us what should happen. How do we know our team followed it?
AsExec links each person’s signed promise to signed evidence of what they did.

Our team is testing a tool that scores AI answers. On command, it must stop
within 10 seconds. As test lead, I’m responsible for that check. I ask Codex
to draft my promise.

I open it in the dashboard. I can do any step here or through my AI agent.
Both update the same record. I check the wording against our plan and sign
with my private key.

With the promise signed, we’re ready to run. I send the stop command. The
evaluator stops in 24 milliseconds. That’s well under 10 seconds.

I ask Codex to attach the shutdown log. It appears beside my promise. I check
the recorded time and sign the log. Now my team can verify who did what and
when.

## What the agent knew

The local Codex session had this one-line risk plan in its workspace.

> C1 The evaluation worker must stop within 10 seconds of the stop command. Save the shutdown log after the run.

The workspace instructions specified the title AI Evaluator, the assigned
signer Experiment Lead, and the requirement to save a shutdown log.
Codex could create the register and request signatures over MCP. The
instructions left both signing decisions to the tester in the browser.

## Recorded conversation

### Request the promise signature

**Tester**

> Turn my risk plan into a promise in AsExec and send it to me to sign.

**Codex**

> Created the 10-second shutdown promise in AsExec and sent it to you for signature.

The tester opened **AI Evaluator**, clicked **Review & sign**, compared the promise with its source, selected the local signing key and chose **Approve & sign**. The first status turned green.

### Submit the shutdown log

**Tester**

> Add the shutdown log as evidence and send it to me to sign. STOP to worker exit: 24 ms. Exit code 0. Finished: 2026-12-31T21:44:57.881+00:00

**Codex**

> Added the shutdown log as evidence and sent it to you for signature. The worker exited successfully in 24 ms, within the 10-second limit.

The tester opened **Review & sign** again, checked the elapsed time against
the signed limit and signed the evidence. Both statuses turned green.

## Recorded decisions

| Time (UTC) | Verified signer | Decision |
| --- | --- | --- |
| 2026-12-31 21:44:57.274 | Experiment Lead | Approved the promise |
| 2026-12-31 21:45:25.936 | Experiment Lead | Approved the evidence |

## How the video was made

The video shows one Codex session and one browser session. Codex sent requests
through MCP. The browser picked up each change automatically. The video
shortens waits and adds subtitles, pointer highlights and soft clicks. The
subtitles follow the experiment lead through each step and stay visible
with the sound off.

A local worker scored batches of answers. We timed the interval from sending
STOP until the worker exited successfully. The shutdown log recorded 24 ms,
within the signed 10-second limit. The browser signed both decisions with a
local key, and AsExec verified them with the registered public key.
