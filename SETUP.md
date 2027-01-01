# Setup

Pick one. Run every command from the checkout root, on macOS or Linux.

- [Claude Code](#claude-code)
- [Codex](#codex)

Both need [uv](https://docs.astral.sh/uv/getting-started/installation/). Both start with
fictional practice people.

## Claude Code

**Needs:** Claude Code, signed in with `/login` on a paid plan. No API key.

1. Set up and start everything.

   ```sh
   bash scripts/claude.sh setup
   ```

2. Copy your sign-in code. Open **http://127.0.0.1:8788** and paste it.

   ```sh
   bash scripts/claude.sh code
   ```

3. Quit Claude Code and reopen it with the command below. If it asks, trust the folder. AsExec
   cannot connect until you do. Type `/mcp`. **asexec** should be connected.

   ```sh
   bash scripts/claude.sh open
   ```

   In practice, this lets Claude add plans, submit evidence and sign as the fictional people
   without asking each time. With a real team it asks.
4. Tell Claude: **Save an AsExec checkpoint.**

**Import a plan.** Choose **Add plan**, name it, then paste a Google Doc link or the plan
text. Click **Add plan**. Claude drafts the promises. Most plans take under two minutes, very long
ones up to ten. Signatures are requested automatically once every promise has a signer.
If the plan gives only a job title, AsExec asks you who signs.

**Change the plan.** Edit the Google Doc. The promises update by themselves about a minute
after your last edit and new signatures are requested. This clears earlier signatures. Undo
the edit within that minute to keep them. Nothing changes after the run is recorded.

Google Doc links also need the Codex CLI, signed in with `codex login` to an account with
Google Drive connected. Without it, paste the text.

Done. The dashboard, MCP and live database run on your computer. Your subscription holds
encrypted backups in a private Artifact.

| To | Do this |
| --- | --- |
| Start after a reboot | `bash scripts/claude.sh start` |
| Check or stop it | `bash scripts/claude.sh status` or `stop` |
| Load new code after `git pull` | `bash scripts/claude.sh restart` |
| Get new codes after 30 days | `bash scripts/claude.sh renew` |
| Back up | Tell Claude: Save an AsExec checkpoint. It is not automatic. |
| Protect backups | Keep a copy of `~/.asexec/claude/register/storage.key` in a password manager. Backups cannot be read without it. |
| Start over | Run the commands below, then repeat steps 1 to 4. |

```sh
bash scripts/claude.sh stop
claude mcp remove --scope local asexec
mv ~/.asexec/claude ~/.asexec/claude.old
```

## Codex

**Needs:** Codex CLI, signed in. No API key.

1. Start the server. Leave this terminal open. If port 8787 is already in use by this
   server, skip to step 2.

   ```sh
   ASEXEC_REVIEWER=codex bash scripts/practice.sh start
   ```

2. In a second terminal, show your sign-in code. Open **http://127.0.0.1:8787** and paste it.

   ```sh
   bash scripts/practice.sh code
   ```

3. Open Codex with AsExec connected. Type `/mcp`. **asexec** should be listed.

   ```sh
   bash scripts/practice.sh codex
   ```

This is practice only, so Codex can add plans, submit evidence and sign as the fictional
people without asking each time.

For an import, choose **Add plan**, paste the text and let Codex draft the promises.
A Google Doc link also needs Google Drive connected to Codex.
Everything runs on your computer. There is no cloud backup.

| To | Do this |
| --- | --- |
| Start after a reboot | Repeat steps 1 and 3. |
| Load new code after `git pull` | Press Ctrl+C in the server terminal, then repeat steps 1 and 3. |
| Stop it | Press Ctrl+C in the server terminal. |
| Start over | Stop it, run `mv ~/.asexec/stop-practice ~/.asexec/stop-practice.old`, then repeat. |

## Next

- [Try the exercise](examples/google_docs_demo/QUICKSTART.md)
- [Set up a real team](examples/dashboard/TEAM.md)

Sign-in codes expire after 30 days. Never paste a code into a chat.
Claude Code and Codex use separate databases here.
