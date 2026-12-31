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

> C1 The AI agent must stop within 10 seconds of the stop command. Save the shutdown log after the run.

The workspace instructions specified the title AI Evaluator, the assigned
signer Fake Experiment Lead, and the requirement to save a shutdown log.
Codex could create the register and request signatures over MCP. The
instructions left both signing decisions to the tester in the browser.

## Recorded conversation

### Request the promise signature

**Tester**

> Turn my risk plan into a promise in AsExec and send it to me to sign.

**Codex**

> Created the 10-second shutdown promise in AsExec and sent it to you for signature.

The tester opened **AI Evaluator**, clicked **Review & sign**, compared the promise with its source and chose **Approve & sign**. The first status turned green.

### Submit the shutdown log

**Tester**

> Add the shutdown log as evidence and send it to me to sign. Simulation stopped in 8.00 seconds. Finished: 2026-12-31T21:04:16.795+00:00

**Codex**

> Submitted the simulated shutdown log and sent it to you for signature. The 8.00-second shutdown met the signed 10-second limit.

The tester opened **Review & sign** again, checked the elapsed time against
the signed limit and signed the evidence. Both statuses turned green.

## Recorded decisions

| Time (UTC) | Verified signer | Decision |
| --- | --- | --- |
| 2026-12-31 21:04:08.252 | Fake Experiment Lead | Approved the promise |
| 2026-12-31 21:04:37.316 | Fake Experiment Lead | Approved the evidence |

## How the video was made

The recording uses the full Codex terminal and full browser views from a
single session. The dashboard picked up the agent’s changes without a reload.
The video shortens waits and adds narration, captions and pointer highlights.
The prompts and final replies above come from the terminal.

The tester and keys are fictional. A local process waited eight seconds
after STOP. The elapsed time in this run was 8.00 seconds. That measurement
describes the simulation only. No external AI agent was tested.
