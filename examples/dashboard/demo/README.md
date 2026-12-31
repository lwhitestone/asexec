# AI Evaluator walkthrough

[Watch the 60-second video](AsExec.mp4) · [Try the practice exercise](../../google_docs_demo/QUICKSTART.md)

Who's responsible for each step of the risk plan? How do you know it was done?
Each person signs a promise, then signs the evidence that shows they kept it.

Use the dashboard or ask an agent through MCP for any step. Switch between
them whenever you like. Both update the same record.

This example follows one promise. The experiment lead signs the ten-second
limit before the run, then checks and signs the shutdown log afterward.
The dashboard shows **Ready to run** after the first signature and
**Fully complete** after the run and the second signature.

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
shortens waits. An illustrated experiment lead explains each step in a speech
bubble. The portrait, commentary, pointer highlights and soft click sounds
were added to the recording. The walkthrough works with the sound off.

A local worker scored batches of answers. We timed the interval from sending
STOP until the worker exited successfully. The shutdown log recorded 24 ms,
within the signed 10-second limit. The browser signed both decisions with a
local key, and AsExec verified them with the registered public key.
