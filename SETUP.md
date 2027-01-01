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
4. Save your first backup. Tell Claude: **Save an AsExec checkpoint.** See [Back up](#back-up).

**Import a plan.** Choose **Add plan**, name it, then paste a Google Doc link or the plan
text. Click **Add plan**. Claude drafts the promises. Most plans take under two minutes, very long
ones up to ten. Signatures are requested automatically once every promise has a signer.
If the plan gives only a job title, AsExec asks you who signs.

**Change the plan.** Edit the Google Doc. The promises update by themselves about a minute
after your last edit and new signatures are requested. This clears earlier signatures. Undo
the edit within that minute to keep them. Nothing changes after the run is recorded.

Google Doc links also need the Codex CLI, signed in with `codex login` to an account with
Google Drive connected. Without it, paste the text.

### Back up

The live database is on your computer, not on Claude. **Backups are not automatic.** Save one
after any work you would not want to lose.

1. Once only: copy the file `~/.asexec/claude/register/storage.key` into a password manager.
   **Without this key nobody can open your backups.** Never paste it into a chat.
2. Each time: open Claude Code with `bash scripts/claude.sh open` and say
   **Save an AsExec checkpoint.**
3. Wait for Claude to say **the checkpoint matches**. If it does not, the backup is not done.

Claude encrypts the whole database and saves it to a private Artifact in your account. Each
backup replaces the last one. Sign-in codes are not included.

To get a backup back, follow [Recover](examples/dashboard/TEAM.md#claude-subscription).

### Everyday commands

| To | Do this |
| --- | --- |
| Start after a reboot | `bash scripts/claude.sh start` |
| Check or stop it | `bash scripts/claude.sh status` or `stop` |
| Load new code after `git pull` | `bash scripts/claude.sh restart` |
| Get new codes after 30 days | `bash scripts/claude.sh renew` |
| Back up | Tell Claude: **Save an AsExec checkpoint.** See [Back up](#back-up). |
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
- [Give the full demo](examples/google_docs_demo/DEMO.md), dashboard and Claude together
- [Set up a real team](examples/dashboard/TEAM.md)

Sign-in codes expire after 30 days. Never paste a code into a chat.
Claude Code and Codex use separate databases here.
