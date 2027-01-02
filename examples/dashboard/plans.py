"""Source passages and revision-guarded publication of accepted register snapshots."""

import re

from examples.google_docs_demo import docs, google
from examples.google_docs_demo.policy import RuleError, digest, require


def passages(plan):
    """Use the same one-based line numbers as the agent. Keep clause bodies verbatim."""
    lines = plan.splitlines()
    result = {f"L{i}": s for i, s in enumerate(lines, 1) if s.strip()}
    blocks = {}
    heads = list(re.finditer(r"(?m)^[ \t]*(C\d+)\b", plan))
    for i, match in enumerate(heads):
        stop = heads[i + 1].start() if i + 1 < len(heads) else len(plan)
        block = plan[match.start() : stop].strip()
        # The risk-plan template ends each clause with its Evidence paragraph.
        end = re.search(r"(?im)^Evidence\s*[•:][^\n]*", block)
        if end:
            block = block[: end.end()]
        blocks.setdefault(match[1], []).append((bool(end), block))
    for key, found in blocks.items():
        # A guide may quote C1 before the plan defines it. Where a label repeats, show the
        # complete clause. Otherwise a quoted line would swallow all the text after it.
        complete = [b for ended, b in found if ended]
        result[key] = "\n".join(dict.fromkeys(complete or [b for _, b in found]))
    for line in lines:
        for key in set(re.findall(r"\bC\d+\b", line)) - result.keys():
            result[key] = line
    return result


def original(text, receipts):
    """Exclude only byte-for-byte known appends. Never trust markers in a Google Doc."""
    for receipt in reversed(receipts):
        size = receipt["size"]
        # The author can add more plan text after a published register.
        # Keep every such edit, excluding at most one exact match per receipt.
        pos = text.rfind("\n\nAsExec · ")
        while pos >= 0:
            if digest(text[pos : pos + size]) == receipt["digest"]:
                text = text[:pos] + text[pos + size :]
                break
            pos = text.rfind("\n\nAsExec · ", 0, pos)
    return text


def snapshot(run):
    title = (
        "Register" if run.get("unified") else "Demo · no experiment ran" if run["demo"] else "Team"
    )
    lines = [
        "",
        "",
        f"AsExec · {run['title']} · v{run['version']}",
        f"{title} · Accepted promises · {run['id']}",
        "Snapshot at signature request. Check the dashboard for decisions and evidence.",
    ]
    for row in run["rows"]:
        phase = {"before": "Pre-run", "post": "Post-run", "approval": "Pre-run approval"}[
            row["phase"]
        ]
        if run.get("unified"):
            phase = {
                "before": "Before run",
                "post": "After run",
                "approval": "Before run · signatures only",
            }[row["phase"]]
        names = ", ".join(s["name"] for s in row["signers"])
        labels = ", ".join(row["clauses"])
        lines.extend(["", f"{row['id']} · {phase} · {names}", row["text"]])
        if row["phase"] != "approval":
            lines.append("Evidence · " + row["need"])
        if labels:
            lines.append("Source · " + labels)
    return "\n".join(lines)


def page(client, doc):
    # Google only returns revisionId for editors on a full documents.get.
    data = client.read(doc)
    require(data.get("documentId") == doc and data.get("tabs"), "Could not read the full plan.")
    return docs.Page({**data, "revisionId": data.get("revisionId")})


def private_copy(client, run):
    title = "AsExec plan " + run["id"]
    # Recover an existing copy if the previous attempt stopped before local commit.
    files = client.call(
        "search",
        special_filter_query_str=(
            f"name = '{title}' and 'root' in parents and trashed = false"
            f" and mimeType = '{google.DOC}'"
        ),
        topn=2,
    )["results"]
    require(len(files) <= 1, "Multiple working copies found. Review them in Drive.")
    if files:
        target = files[0]["id"]
    else:
        copied = client.call(
            "copy_file",
            url=f"https://docs.google.com/document/d/{run['doc']}/edit",
            new_title=title,
            parent_folder="root",
        )
        require(
            copied.get("success") and copied.get("id"),
            "Google Drive could not copy the view-only plan.",
        )
        target = copied["id"]
    require(target != run["doc"], "Could not identify a separate working copy.")
    client.private(target)
    return target


def publish(run, published):
    """Append once per accepted register version. Keep the source as the signing reference."""
    if run.get("publishedVersion") == run["version"]:
        return
    source = run["doc"]
    addition = snapshot(run)
    try:
        with google.Google() as client:
            current = page(client, source)
            target = source
            if not current.rev:
                target = run.get("copyDoc") or private_copy(client, run)
                if run.get("copyDoc"):
                    client.private(target)
                run["copyDoc"] = target
                current = page(client, target)
            require(current.rev, "The working document is not editable.")
            history = published.setdefault(target, [])
            # A newly copied plan may already contain earlier snapshots.
            if target != source and not history:
                history.extend(published.get(source, []))
            text = current.unmarked_plan()
            already = text.endswith(addition)
            base = text[: -len(addition)] if already else text
            require(
                digest(original(base, history)) == run["plan"],
                "Plan changed before publication. Review the working document.",
            )
            if not already:
                location = dict(tabId=current.tab, index=current.index(len(text)))
                client.batch(
                    target, current.rev, [dict(insertText=dict(location=location, text=addition))]
                )
                require(
                    page(client, target).unmarked_plan() == text + addition,
                    "Could not verify the accepted register in Google Docs. Check the document.",
                )
            receipt = dict(
                size=len(addition),
                digest=digest(addition),
                version=run["version"],
                document=target,
                mode="source" if target == source else "private copy",
            )
            history.append(receipt)
            run.update(publication=receipt, publishedVersion=run["version"])
    except (OSError, KeyError) as exc:
        raise RuleError(
            "Could not verify the Google Docs update. Check access and retry the request."
        ) from exc
