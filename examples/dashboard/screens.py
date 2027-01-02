"""Screen-level projections for agents. The authenticated board remains authoritative."""

import json
from typing import Literal

from examples.google_docs_demo.policy import require

from .board import administrator_packet, lookup

Screen = Literal[
    "experiments",
    "people",
    "directoryHistory",
    "activity",
    "promises",
    "plan",
    "evidence",
    "pending",
    "history",
    "changes",
    "comments",
    "drafts",
    "checks",
    "archive",
]


def signing_packet(view, actor, run, promise, kind, signer, cover):
    r = lookup(view["runs"], run)
    row = lookup(r["rows"], promise)
    signer = signer or actor
    entry = next((s for s in row["signers"] if s["name"] == signer), None)
    payload = entry and entry.get("packets", {}).get(kind)
    require(payload and not r.get("archived"), "No matching pending request.")
    if cover:
        person = next(
            (
                p
                for p in view["people"] + view["demoPeople"]
                if p["name"] == actor and p["status"] in ("Approved", "Demo")
            ),
            None,
        )
        require(
            person and signer != actor,
            "Use your own approved administrator key for another signer.",
        )
        require(
            not person.get("demo") or json.loads(payload).get("fakeSigner"),
            "Only cover another fake signer.",
        )
        payload = administrator_packet(payload, person)
    return dict(
        run=run, revision=r["revision"], payload=payload, forSigner=signer if cover else None
    )


def screen(
    view,
    actor,
    screen,
    run=None,
    promise=None,
    query="",
    sort="",
    descending=False,
    mine=False,
    phase=None,
    offset=0,
    limit=25,
    open_only=False,
):
    runs = view["runs"]
    people = view["people"] + view["demoPeople"]
    result = dict(revision=view["revision"], screen=screen, accountName=actor)
    if screen in ("experiments", "archive"):

        def summary(r):
            count = len(r["rows"])
            signed = sum(all(s["status"] == "approved" for s in p["signers"]) for p in r["rows"])
            return dict(
                promises=count,
                signed=signed / (count or 1),
                stage="closed"
                if r["post"]
                else "open"
                if r["finished"]
                else "pre"
                if r["pre"]
                else "review",
            )

        rows = [
            {
                k: r.get(k)
                for k in (
                    "id",
                    "title",
                    "revision",
                    "version",
                    "read",
                    "pre",
                    "post",
                    "readyCheck",
                    "finished",
                    "notice",
                    "archived",
                )
            }
            | summary(r)
            for r in runs
            if bool(r.get("archived")) == (screen == "archive")
        ]
        rows.reverse()
    elif screen == "people":
        rows = [
            dict(
                p,
                profile="Fake" if p["status"] == "Demo" else p["status"],
                file=dict(alg="ed25519", version=1, keyid=p["keyid"], public_key=p["public_key"]),
            )
            for p in sorted(people, key=lambda p: p["name"].casefold())
        ]
    elif screen in ("directoryHistory", "activity"):
        rows = [e for e in view[screen] if not run or e.get("run") == run]
    else:
        r = lookup(runs, run)
        result.update(
            run=run, revision=r["revision"], title=r["title"], pre=r["pre"], post=r["post"]
        )

        def matches(row):
            return (not promise or row["id"] == promise) and (not phase or row["phase"] == phase)

        if screen == "plan":
            rows = [
                {
                    k: r.get(k)
                    for k in (
                        "doc",
                        "sourceText",
                        "plan",
                        "sources",
                        "review",
                        "publication",
                        "agentReview",
                        "sourceChanged",
                    )
                }
            ]
        elif screen == "checks":
            rows = [
                {
                    k: r.get(k)
                    for k in (
                        "blockers",
                        "readyCheck",
                        "promisesSigned",
                        "runRecord",
                        "finished",
                        "sourceChanged",
                        "canReport",
                        "archived",
                    )
                }
            ]
        elif screen in ("history", "changes", "comments", "drafts"):
            rows = (
                r["history"]
                if screen == "changes"
                else r.get("currentComments", [])
                if screen == "comments"
                else r["events"]
            )
            rows = [
                e
                for e in rows
                if (not promise or e.get("id") == promise or promise in (e.get("ids") or []))
                and (screen != "drafts" or e.get("kind") == "wording")
            ]
        elif screen == "pending":
            result["slackMessages"] = [
                dict(to=name, text=text)
                for name, text in r.get("messages", {}).items()
                if name != actor
            ]
            rows = [
                dict(
                    id=p["id"],
                    text=p["text"],
                    phase=p["phase"],
                    signer=s["name"],
                    title=s.get("title"),
                    kind=k,
                    mine=s["name"] == actor,
                    request=p.get(k + "Request"),
                )
                for p in r["rows"]
                if matches(p) and not r.get("archived")
                for s in p["signers"]
                if not mine or s["name"] == actor
                for k in s.get("packets", {})
            ]
            rows.sort(key=lambda x: not x["mine"])
        else:
            rows = []
            for p in r["rows"]:
                if not matches(p) or (screen == "evidence" and p["phase"] == "approval"):
                    continue
                assigned = any(s.get("packets") and s["name"] == actor for s in p["signers"])
                done = not p.get("deletion") and all(
                    s.get("status") == "approved"
                    and (p["phase"] == "approval" or s.get("result") == "fulfilled")
                    for s in p["signers"]
                )
                if (mine and not assigned) or (open_only and done):
                    continue
                signers = [
                    {
                        k: v
                        for k, v in s.items()
                        if k not in ("packets", "promiseReceipt", "evidenceReceipt")
                    }
                    for s in p["signers"]
                ]
                rows.append(
                    {k: v for k, v in p.items() if k != "signers"}
                    | dict(
                        mine=assigned,
                        signers=signers,
                        due=p["phase"],
                        promise=p.get("summary") or p["text"],
                        evidence="Not required"
                        if p["phase"] == "approval"
                        else p["note"] or "Pending",
                        promiseSignatures=[(s["name"], s["status"], s["at"]) for s in signers],
                        evidenceSignatures=[
                            (s["name"], s["result"], s["resultAt"]) for s in signers
                        ]
                        if p["phase"] != "approval"
                        else "N/A",
                        done=done,
                        source={k: r.get("sources", {}).get(k) for k in p.get("clauses", [])},
                    )
                )
            rows.sort(key=lambda x: not x["mine"])
    if query:
        rows = [
            item
            for item in rows
            if query.casefold() in json.dumps(item, ensure_ascii=False).casefold()
        ]
    if sort:
        require(not rows or any(sort in x for x in rows), "Choose a field on this screen.")

        def key(item):
            value = item.get(sort)
            if sort == "stage":
                value = ("review", "pre", "open", "closed").index(value)
            if sort == "id" and str(value).startswith("P") and str(value)[1:].isdigit():
                value = int(value[1:])
            return (
                value is None,
                isinstance(value, (int, float)),
                value if isinstance(value, (int, float)) else str(value).casefold(),
            )

        rows.sort(key=key, reverse=descending)
    return dict(result, total=len(rows), items=rows[offset : offset + limit])
