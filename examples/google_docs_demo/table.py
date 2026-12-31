"""Native promise register. Only the cell contents and named source ranges are inputs."""

import re

from .policy import require

LEGACY_TIMED = ["Promise", "Who signs", "Commitment", "Fulfillment"]
TIMED = ["Promise", "Who signs", "Fulfillment"]
OLD_SIGNATURES = ["Promise", "Promise signatures", "Fulfillment", "Fulfillment signatures"]
SIGNATURES = ["Promise", "Promise signatures", "Evidence", "Evidence signatures"]
SIGNATURE_HEADERS = (SIGNATURES, OLD_SIGNATURES)
GUIDE = (
    "✓ opens a signed promise. Add the outcome and evidence below the timing. "
    "The last column links to signed results."
)
FIRST_GUIDE = (
    "A ✓ links to a signed promise. Add notes below the timing. "
    "The last column links to signed results."
)
THREE_COLUMN_GUIDE = (
    "Sign each promise first. For checks and later work, sign the result when due. "
    "Evidence links appear below the signed result."
)
LEGACY_GUIDE = (
    "Sign each promise first. “Not required” means the approval alone is enough. "
    "Signed results and evidence links appear below the timing in Fulfillment."
)
TIMING = {
    "Approval": "Fulfilled when everyone listed has signed.",
    "Before launch": "Before experiment starts",
    "After run": "After experiment completes",
}
BY_LABEL = {label: key for key, label in TIMING.items()}
BY_LABEL[TIMING["Approval"].removesuffix(".")] = "Approval"
# Older documents used these labels for approval by signature.
BY_LABEL["Not required"] = "Approval"
BY_LABEL["Fulfilled when all required signatures are verified."] = "Approval"
NEEDED = "\nEvidence needed · "
OLD_GUIDE = (
    "Sign each promise before launch. An approval needs no second signature. "
    "For other promises, each signer signs the result when due and includes any required evidence."
)
HEADER = ["Promise", "Who signs", "Status"]
DIRECT = (
    "Sign an approval or completed check once. For future work, sign the promise before launch "
    "and the result when due. A signed failure still leaves the promise unmet."
)
LEGEND = (
    "Each person signs the promise first, then signs the result when due. "
    "Fulfillment requires a successful result and any evidence the promise calls for."
)


GUIDES = (GUIDE, FIRST_GUIDE, THREE_COLUMN_GUIDE, LEGACY_GUIDE, OLD_GUIDE, DIRECT, LEGEND)
RECEIPT = re.compile(
    r"Evidence · (?:Pre|Post)-run|Review · (?:Jane Doe|Alex Sample)(?: · (?:Pending|Declined))?"
    r"|Result · [^·]+ · "
    r"(?:fulfilled|violated|blocked|not verified|reviewed not applicable|stale)"
)


def status(names, count, evidence):
    prefix = "Signer needed" if names in ([], ["Unassigned"]) else f"{count} of {len(names)} signed"
    return prefix if evidence == "Signed decision" else f"{prefix}. {evidence}"


PENDING = " · Pending"
SIGNED = " ✓"
APPROVAL_ONLY = "N/A · Promise signatures complete this approval."


def promise_suffix(name, url):
    if name == "Unassigned":
        return ""
    return SIGNED if url else PENDING


def result_signatures(row, proofs):
    """Visible fourth column. Only the verifier supplies receipt URLs."""
    if row["applies"] == "Approval":
        return {APPROVAL_ONLY: None}
    signed = {
        key.removeprefix("Result · "): url
        for key, url in proofs.items()
        if key.startswith("Result · ")
    }
    reviewers = [k.split(" · ")[1] for k in proofs if k.startswith("Review · ")]
    for name in reviewers or row["actors"]:
        if not any(k.startswith(name + " · ") for k in signed):
            signed[name + PENDING] = None
    return signed or {"Signer needed": None}


def cells(promises):
    matrix = [SIGNATURES]
    for row in promises:
        names = row["actors"]
        heading = row["id"]
        timing = row["applies"]
        action = row["commitment"]
        result = row["evidence"]
        if timing in TIMING:
            default = "By approval" if timing == "Approval" else "Signed result"
            if result != default:
                action += NEEDED + result
            result = TIMING[timing]
        else:
            heading += "  " + timing
        matrix.append(
            [
                heading + "\n" + action,
                "\n".join(name + promise_suffix(name, None) for name in names) or "Unassigned",
                result,
                "\n".join(result_signatures(row, {})),
            ]
        )
    return matrix


def insert(tab, at, matrix, width):
    """Layout of a new Docs table: newline, table start, then row and cell markers."""

    def pt(n):
        return dict(magnitude=n, unit="PT")

    def loc(i):
        return dict(tabId=tab, index=i)

    def span(i, n):
        return dict(tabId=tab, startIndex=i, endIndex=i + n)

    n = len(matrix[0])
    widths = (0.397, 0.192, 0.218, 0.193) if n == 4 else (0.49, 0.21, 0.3)
    start = loc(at + 1)
    batch = [dict(insertTable=dict(rows=len(matrix), columns=n, location=loc(at)))]
    for col, fraction in enumerate(widths):
        batch.append(
            dict(
                updateTableColumnProperties=dict(
                    tableStartLocation=start,
                    columnIndices=[col],
                    tableColumnProperties=dict(
                        widthType="FIXED_WIDTH", width=pt(int(width * fraction))
                    ),
                    fields="widthType,width",
                )
            )
        )
    style = dict(backgroundColor=dict(color=dict(rgbColor=dict(red=0.88, green=0.93, blue=0.98))))
    batch.append(
        dict(
            updateTableCellStyle=dict(
                tableRange=dict(
                    tableCellLocation=dict(tableStartLocation=start, rowIndex=0, columnIndex=0),
                    rowSpan=1,
                    columnSpan=n,
                ),
                tableCellStyle=style,
                fields="backgroundColor",
            )
        )
    )
    batch.append(
        dict(
            updateTableRowStyle=dict(
                tableStartLocation=start,
                tableRowStyle=dict(preventOverflow=True),
                fields="preventOverflow",
            )
        )
    )
    batch.append(dict(pinTableHeaderRows=dict(tableStartLocation=start, pinnedHeaderRowsCount=1)))
    # In reverse order the native offsets of all earlier, still empty cells are fixed.
    for i in reversed(range(len(matrix))):
        for j in reversed(range(n)):
            text = matrix[i][j]
            pos = at + 4 + (2 * n + 1) * i + 2 * j
            entire = span(pos, len(text.encode("utf-16-le")) // 2)
            batch.append(dict(insertText=dict(location=loc(pos), text=text)))
            batch.append(
                dict(
                    updateTextStyle=dict(
                        range=entire,
                        textStyle=dict(fontSize=pt(10), bold=i == 0),
                        fields="fontSize,bold",
                    )
                )
            )
            if i and j == 0:
                first = len(text.split("\n")[0].encode("utf-16-le")) // 2
                batch.append(
                    dict(
                        updateTextStyle=dict(
                            range=span(pos, first), textStyle=dict(bold=True), fields="bold"
                        )
                    )
                )
    return batch


def value(cell):
    return "".join(
        e["textRun"]["content"] for block in cell["content"] for e in block["paragraph"]["elements"]
    ).removesuffix("\n")


def signer(text, split):
    name = text.strip()
    if split:
        for suffix in (SIGNED, PENDING):
            if name.endswith(suffix):
                return name.removesuffix(suffix).rstrip(), suffix
    return name, ""


def populated(table):
    """Clearing every cell in Docs leaves a blank native row. Keep the physical indexes aligned."""
    return [
        r
        for i, r in enumerate(table["tableRows"])
        if not i or any(value(c).strip() for c in r["tableCells"])
    ]


def add_link(result, field, offset, label, target):
    """Docs can split one hyperlink into many text runs after a font change."""
    if result:
        last = result[-1]
        if (
            last["field"] == field
            and last["offset"] + len(last["label"]) == offset
            and last["target"] == target
        ):
            last["label"] += label
            return
    result.append(dict(field=field, offset=offset, label=label, target=target))


def author_links(grid):
    """Author cells include the promise and timing. Name links and result lines are generated."""
    result = []
    split = headers(grid) in SIGNATURE_HEADERS
    for row in populated(grid)[1:]:
        cells = row["tableCells"]
        pid = value(cells[0]).split()[0]
        for field, blocks in (
            ("promise", cells[0]["content"]),
            ("timing", cells[2 if split else -1]["content"][:1]),
        ):
            offset = 0
            for block in blocks:
                for element in block["paragraph"]["elements"]:
                    run = element["textRun"]
                    if target := run.get("textStyle", {}).get("link"):
                        add_link(
                            result,
                            f"{pid} {field}",
                            offset,
                            run["content"],
                            target.get("url") or target,
                        )
                    offset += len(run["content"])
    return result


def moved_sources(grid, previous, plan, rows):
    """Rebase hidden line numbers only when the same unique paragraph moved."""
    old, new = previous["plan"].splitlines(), plan.splitlines()
    before = {r["id"]: r["clauses"] for r in previous["register"]}
    moved = {
        f"L{i}": f"L{new.index(line) + 1}"
        for i, line in enumerate(old, 1)
        if line.strip() and old.count(line) == new.count(line) == 1
    }
    revised = []
    for row, physical in zip(rows, populated(grid)[1:], strict=True):
        first = value(physical["tableCells"][0]).split("\n", 1)[0]
        if first.strip() == row["id"] and row["clauses"] == before.get(row["id"]):
            row = dict(row, clauses=[moved.get(c, c) for c in row["clauses"]])
        revised.append(row)
    return revised


def source_requests(tab, before, after):
    """Change only generated source labels, leaving the entire native table in place."""
    batch = []
    for old, new in zip(before, after, strict=True):
        if old == new:
            continue
        require(dict(old, clauses=new["clauses"]) == new, "Review edited row")
        key = "risk.sources." + old["id"] + "."
        group = tab["namedRanges"][key + ".".join(old["clauses"])]
        (marker,) = group["namedRanges"]
        (span,) = marker["ranges"]
        batch.append(dict(deleteNamedRange=dict(namedRangeId=marker["namedRangeId"])))
        batch.append(
            dict(
                createNamedRange=dict(
                    name=key + ".".join(new["clauses"]),
                    range=dict(span, tabId=tab["tabId"]),
                )
            )
        )
    return batch


def decode(table, ranges, proofs=None, notes=None):
    """Named ranges keep clause IDs out of the visible cells. Never grant authority here."""

    physical = populated(table)
    grid = [[value(c) for c in row["tableCells"]] for row in physical]
    require(
        grid
        and grid[0]
        in (*SIGNATURE_HEADERS, TIMED, LEGACY_TIMED, HEADER, [*HEADER[:2], "Required evidence"])
        and all(len(row) == len(grid[0]) for row in grid),
        "Restore the promise columns and header row",
    )
    sources = {}
    for name, group in ranges.items():
        if not name.startswith("risk.sources."):
            continue
        pid, *clauses = name.split(".")[2:]
        require(
            pid not in sources
            and len(group["namedRanges"]) == 1
            and clauses
            and all(re.fullmatch(r"[LC]\d+", source) for source in clauses),
            "Ambiguous source reference",
        )
        sources[pid] = clauses
    split = grid[0] in SIGNATURE_HEADERS
    rows = []
    for i, row in enumerate(grid[1:], 1):
        action, names, *tail = row
        evidence = tail[0] if split else tail[-1]
        heading, _, commitment = action.partition("\n")
        require(heading.strip(), "Restore the promise ID or clear the entire row for review")
        pid, *fields = heading.split(maxsplit=1)
        # For added rows, authors can enter the source immediately after the ID.
        require(
            re.fullmatch(r"P[1-9]\d*", pid) and (fields or split or grid[0] == TIMED),
            "Use a promise ID and timing on the first line",
        )
        timing = fields[0] if fields else ""
        clauses = sources.get(pid, [])
        if (split or grid[0] == TIMED) and re.fullmatch(r"[LC]\d+(?: [LC]\d+)*", timing):
            clauses = timing.split()
            timing = ""
        elif match := re.fullmatch(r"((?:[LC]\d+ )+)(.+)", timing):
            clauses = match[1].split()
            timing = match[2]
        require(clauses, f"Add a source after {pid}, for example {pid} L1 Before launch")
        actors = [signer(name, split)[0] for name in names.split("\n")]
        if proofs is not None:
            require(pid not in proofs, "Duplicate promise ID")
            results = {}
            if split:
                for block in physical[i]["tableCells"][3]["content"]:
                    caption = value({"content": [block]})
                    label = "Result · " + caption
                    if RECEIPT.fullmatch(label):
                        results[label] = link(block)
            cells_in_row = physical[i]["tableCells"]
            signed = {}
            for j, block in enumerate(cells_in_row[1]["content"]):
                if (url := link(block)) is not None:
                    signed[actors[j]] = url
            draft = []
            links = []
            evidence, *lines = evidence.split("\n")
            for line, block in zip(
                lines, cells_in_row[2 if split else -1]["content"][1:], strict=True
            ):
                if not receipt(line, pid, split, actors):
                    require(
                        split or not line.startswith(("Result ·", "Evidence ·")),
                        "Review unexpected text in the result cell",
                    )
                    draft.append(line)
                    offset = 0
                    for e in block["paragraph"]["elements"]:
                        run = e["textRun"]
                        target = run.get("textStyle", {}).get("link")
                        label = run["content"].rstrip("\n")
                        if target and label:
                            # Distinguish repeated captions even when an outcome is prepended.
                            field = f"{draft.count(line)} {line}"
                            add_link(links, field, offset, label, target.get("url") or target)
                        offset += len(label)
                    continue
                require(line not in results, "Duplicate result entry")
                # Docs can remove the hyperlink while leaving its caption.
                # Preserve the mismatch so verify --update repairs it from records.
                results[line] = link(block)
            if notes is not None and (any(x.strip() for x in draft) or links):
                notes[pid] = dict(text="\n".join(draft).strip(), links=links)
            if signed or results:
                proofs[pid] = [signed, results]
        if not timing:
            require(evidence in BY_LABEL, f"Review evidence timing for {pid}")
            timing = BY_LABEL[evidence]
            commitment, separator, detail = commitment.partition(NEEDED)
            evidence = (
                detail
                if separator
                else ("By approval" if timing == "Approval" else "Signed result")
            )
        if grid[0] == HEADER:
            prefix = re.match(
                r"^(?:\d+ of \d+ signed|External auditor needed|Signer needed)(?:\. |\.?$)",
                evidence,
            )
            if prefix:
                evidence = evidence[prefix.end() :] or "Signed decision"
        require(
            all(
                x.strip() and not re.search(r"[|\r\n]", x)
                for x in [timing, commitment, *actors, evidence]
            )
            and "+" not in names,
            f"Review {pid}. Use two lines for the promise, one per signer and one for evidence.",
        )
        rows.append(
            dict(
                id=pid,
                clauses=clauses,
                commitment=commitment,
                actors=actors,
                applies=timing,
                evidence=evidence,
            )
        )
    return rows


def receipt(line, pid, split, actors=()):
    if line.startswith("Review · ") and (pid != "P2" or "Authorized external owner" not in actors):
        return False
    if split and line.startswith("Result · "):
        return False
    return RECEIPT.fullmatch(line)


def headers(grid):
    return [value(c) for c in grid["tableRows"][0]["tableCells"]]


def display_matches(grid, rows, proofs):
    """An unlinked checkmark or a changed caption must also be repaired on refresh."""
    if headers(grid) not in SIGNATURE_HEADERS:
        return True
    for row, item in zip(populated(grid)[1:], rows, strict=True):
        _, names, _, results = row["tableCells"]
        signed, outcomes = proofs.get(item["id"], ({}, {}))
        for line in names["content"]:
            name, suffix = signer(value({"content": [line]}), True)
            if suffix != promise_suffix(name, signed.get(name)):
                return False
        actual = [(value({"content": [block]}), link(block)) for block in results["content"]]
        if actual != list(result_signatures(item, outcomes).items()):
            return False
    return True


def link(block):
    links = {
        (style.get("url", "") if (style := e["textRun"].get("textStyle", {}).get("link")) else None)
        for e in block["paragraph"]["elements"]
        if e["textRun"]["content"].strip("\n")
    }
    # Treat mixed or non-URL receipt links as damaged display for verify --update.
    return next(iter(links), None) if len(links) <= 1 else ""


def format_requests(tab, start, end, rows, style, *, guide=True):
    width = style.get("pageSize", {}).get("width", {}).get("magnitude", 612)
    width -= sum(style.get(k, {}).get("magnitude", 72) for k in ("marginLeft", "marginRight"))
    require(width >= 200, "Insufficient space for the register")
    grid = cells(rows)
    legend = GUIDE if guide else ""
    batch = [
        dict(deleteContentRange=dict(range=dict(tabId=tab, startIndex=start, endIndex=end))),
    ]
    if legend:
        batch.extend(
            [
                dict(insertText=dict(location=dict(tabId=tab, index=start), text=legend)),
                dict(
                    updateTextStyle=dict(
                        range=dict(tabId=tab, startIndex=start, endIndex=start + len(legend)),
                        textStyle=dict(fontSize=dict(magnitude=10, unit="PT"), bold=False),
                        fields="fontSize,bold",
                    )
                ),
            ]
        )
    batch.extend(insert(tab, start + len(legend), grid, width - 4))
    # Each first-cell paragraph break moves with the author-editable promise.
    offset = start + len(legend) + 4
    for i, row in enumerate(grid):
        if i:
            item = rows[i - 1]
            source = ".".join([item["id"], *item["clauses"]])
            pos = offset + len(row[0].split("\n")[0].encode("utf-16-le")) // 2
            batch.append(
                dict(
                    createNamedRange=dict(
                        name="risk.sources." + source,
                        range=dict(tabId=tab, startIndex=pos, endIndex=pos + 1),
                    )
                )
            )
        offset += 2 * len(row) + 1 + sum(len(x.encode("utf-16-le")) // 2 for x in row)
    return batch


def record_links(tab, grid, delta, proofs, rows):
    """Update only name links and generated result lines. Never rewrite the authored cells."""
    batch = []

    def span(a, b):
        return dict(tabId=tab, startIndex=a + delta, endIndex=b + delta)

    def set_link(a, b, url):
        style = dict(link=dict(url=url)) if url else {}
        batch.append(dict(updateTextStyle=dict(range=span(a, b), textStyle=style, fields="link")))

    def insert(pos, text):
        batch.append(dict(insertText=dict(location=dict(tabId=tab, index=pos + delta), text=text)))
        return pos + len(text.encode("utf-16-le")) // 2

    def update_signatures(cell, labels):
        existing = [(value({"content": [b]}), link(b)) for b in cell["content"]]
        if existing == list(labels.items()):
            return
        pos, end = cell["content"][0]["startIndex"], cell["content"][-1]["endIndex"] - 1
        if end > pos:
            batch.append(dict(deleteContentRange=dict(range=span(pos, end))))
        for i, (label, url) in enumerate(labels.items()):
            end = insert(pos, ("\n" if i else "") + label)
            set_link(pos + int(bool(i)), end, url)
            pos = end

    header = headers(grid)
    split = header in SIGNATURE_HEADERS
    for row, item in reversed(list(zip(populated(grid)[1:], rows, strict=True))):
        _, names, count, *rest = row["tableCells"]
        results = rest[0] if rest and not split else count
        pid = item["id"]
        signed, outcomes = proofs.get(pid, ({}, {}))
        if split:
            update_signatures(rest[0], result_signatures(item, outcomes))
            outcomes = {k: v for k, v in outcomes.items() if not k.startswith("Result · ")}
        pos = results["content"][-1]["endIndex"] - 1
        # The first line is the rule. Only generated receipts below it belong to us.
        for block in reversed(results["content"][1:]):
            if receipt(value({"content": [block]}), pid, split, item["actors"]):
                a, b = block["startIndex"] - 1, block["endIndex"] - 1
                batch.append(dict(deleteContentRange=dict(range=span(a, b))))
                pos -= b - a
        for line, url in outcomes.items():
            end = insert(pos, "\n" + line)
            set_link(pos + 1, end, url)
            pos = end
        if header in (HEADER, LEGACY_TIMED):
            first = count["content"][0]
            before = "".join(
                e["textRun"]["content"] for e in first["paragraph"]["elements"]
            ).removesuffix("\n")
            after = status(
                item["actors"], len(signed), "Signed decision" if rest else item["evidence"]
            )
            if before != after:
                start = first["startIndex"]
                batch.append(
                    dict(deleteContentRange=dict(range=span(start, first["endIndex"] - 1)))
                )
                batch.append(
                    dict(insertText=dict(location=dict(tabId=tab, index=start + delta), text=after))
                )
                set_link(start, start + len(after.encode("utf-16-le")) // 2, None)
        for block in reversed(names["content"]):
            text = value({"content": [block]})
            name, suffix = signer(text, split)
            url = signed.get(name)
            end = block["endIndex"] - 1
            wanted = promise_suffix(name, url) if split else ""
            if suffix != wanted:
                # Edit only the generated suffix. Keep the author's name and formatting.
                pos = block["startIndex"] + len(text.rstrip().encode("utf-16-le")) // 2
                start = pos - len(suffix)
                if suffix:
                    batch.append(dict(deleteContentRange=dict(range=span(start, pos))))
                if wanted:
                    insert(start, wanted)
                end += len(wanted) - len(suffix)
            if url != link(block) or suffix != wanted:
                set_link(block["startIndex"], end, url)
    return batch
