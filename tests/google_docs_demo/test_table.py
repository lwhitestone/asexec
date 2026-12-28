"""Native structure and editable cells, independent of the text-only transport double."""

from copy import deepcopy

import pytest

from examples.google_docs_demo import docs, table


def native(rows):
    def cell(value):
        return dict(
            content=[dict(paragraph=dict(elements=[dict(textRun=dict(content=value + "\n"))]))]
        )

    return dict(tableRows=[dict(tableCells=[cell(v) for v in row]) for row in rows])


def test_read_edits_without_promoting_status_or_changing_owners():
    mark = {"risk.sources.P1.L7": {"namedRanges": [{}]}}
    grid = [
        table.HEADER,
        ["P1  During inspection\nReview the readings 🧪", "Ari\nSam", "0 of 2 signed. Signed log"],
    ]
    body = native(grid)
    rows = table.decode(body, mark)
    assert rows[0]["actors"] == ["Ari", "Sam"]
    assert rows[0]["clauses"] == ["L7"]
    assert table.cells(rows) == [
        table.SIGNATURES,
        [grid[1][0], "Ari · Pending\nSam · Pending", "Signed log", "Ari · Pending\nSam · Pending"],
    ]
    grid[1][0] = "P1  After inspection\nRecord all readings"
    grid[1][1] = "Ari"
    grid[1][2] = "Signed record of all readings"
    grid.append(["P2 L2 Before departure\nInspect the vessel", "Sam", "Inspection report"])
    revised = table.decode(native(grid), mark)
    assert revised[0]["applies"] == "After inspection"
    assert revised[0]["actors"] == ["Ari"]
    assert revised[0]["commitment"] == "Record all readings"
    assert revised[1]["clauses"] == ["L2"]
    assert docs.parse_register(docs.register(revised, custom=True), custom=True) == revised
    assert [r["id"] for r in table.decode(native(grid[:1] + grid[2:]), mark)] == ["P2"]


@pytest.mark.parametrize(
    "value", ["P1 Before", "P1 Before\nA\nB", "P1 Before\nI | consent", "P1 Before\n"]
)
def test_corrupt_action_blocks_review(value):
    with pytest.raises(ValueError):
        table.decode(
            native([table.HEADER, [value, "Ari", "Report"]]),
            {"risk.sources.P1.L2": {"namedRanges": [{}]}},
        )


def test_no_source_or_hidden_extra_cell():
    grid = [table.HEADER, ["P1 Before\nApprove the plan", "Jo", "Approval"]]
    with pytest.raises(ValueError, match="source"):
        table.decode(native(grid), {})
    broken = deepcopy(grid)
    broken[1].append("Another obligation")
    with pytest.raises(ValueError, match="columns"):
        table.decode(native(broken), {})


def test_marker_positions_use_utf16_and_keep_real_files_out_of_the_table():
    rows = [
        dict(
            id="P1",
            clauses=["L1"],
            commitment="Review 🛶",
            actors=["Jo", "Lee"],
            evidence="Log",
            applies="Before",
        ),
        dict(
            id="P2",
            clauses=["L3", "L4"],
            commitment="Test",
            actors=["Lee"],
            evidence="Checklist",
            applies="After",
        ),
    ]
    requests = table.format_requests("tab", 18, 190, rows, {})
    markers = [r["createNamedRange"] for r in requests if "createNamedRange" in r]
    assert markers[1]["name"] == "risk.sources.P2.L3.L4"
    assert markers[1]["range"]["startIndex"] - markers[0]["range"]["startIndex"] == 9 + docs.units(
        "Review 🛶\nJo · Pending\nLee · PendingLogJo · Pending\nLee · PendingP2  After"
    )
    visible = [r["insertText"]["text"] for r in requests if "insertText" in r]
    assert not any("L1" in v or "|" in v for v in visible)
    assert set(table.SIGNATURES) <= set(visible)
    assert not any(" of 2 signed" in text for text in visible)


def test_timed_register_ignores_forged_counts_and_preserves_result_requirements():
    rows = [
        dict(
            id="P1",
            actors=["Pat"],
            applies="Approval",
            commitment="Approve plan",
            clauses=["L1"],
            evidence="By approval",
        ),
        dict(
            id="P2",
            actors=["Jo"],
            applies="Before launch",
            commitment="Test stop",
            clauses=["L2"],
            evidence="Log",
        ),
        dict(
            id="P3",
            actors=["Jo"],
            applies="After run",
            commitment="Archive",
            clauses=["L3"],
            evidence="Signed result",
        ),
    ]
    grid = table.cells(rows)
    assert grid[0] == ["Promise", "Promise signatures", "Fulfillment", "Fulfillment signatures"]
    assert grid[1] == [
        "P1\nApprove plan",
        "Pat · Pending",
        "Fulfilled when everyone listed has signed.",
        "No fulfillment signature required. Promise signatures alone complete this approval.",
    ]
    assert grid[2] == [
        "P2\nTest stop\nEvidence needed · Log",
        "Jo · Pending",
        "Before experiment starts",
        "Jo · Pending",
    ]
    assert grid[3] == ["P3\nArchive", "Jo · Pending", "After experiment completes", "Jo · Pending"]
    legacy = [table.LEGACY_TIMED] + [
        [
            r["id"] + "  " + r["applies"] + "\n" + r["commitment"],
            r["actors"][0],
            "Approved by everyone",
            r["evidence"],
        ]
        for r in rows
    ]
    ranges = {f"risk.sources.P{i}.L{i}": {"namedRanges": [{}]} for i in range(1, 4)}
    proofs = {}
    assert table.decode(native(grid), ranges, proofs) == rows and not proofs
    assert table.decode(native(legacy), ranges, {}) == rows
    previous = deepcopy(grid)
    for label in (
        grid[1][2].removesuffix("."),
        "Not required",
        "Fulfilled when all required signatures are verified.",
    ):
        previous[1][2] = label
        assert table.cells(table.decode(native(previous), ranges, {})) == grid
    previous[1][2] = "Fulfilled"
    with pytest.raises(ValueError, match="timing"):
        table.decode(native(previous), ranges, {})
    grid[3][0] = "P3 L3\nArchive"
    assert table.decode(native([grid[0], grid[3]]), {}) == [rows[2]]
    grid[2][0] += " and witness"
    assert table.decode(native(grid), ranges)[1]["evidence"] == "Log and witness"


def test_result_without_hyperlink_can_be_repaired_but_extra_text_needs_review():
    grid = native([table.TIMED, ["P1 L1\nReport", "Lee", "After experiment completes"]])
    cells = grid["tableRows"][1]["tableCells"]
    block = deepcopy(cells[2]["content"][0])
    cells[2]["content"].append(block)
    text = block["paragraph"]["elements"][0]["textRun"]
    label = "Result · Lee · fulfilled"
    text["content"] = label + "\n"
    proofs = {}
    assert table.decode(grid, {}, proofs)[0]["applies"] == "After run"
    assert proofs["P1"][1] == {label: None}
    text["content"] = "Result · Lee must archive the tally\n"
    with pytest.raises(ValueError, match="unexpected text"):
        table.decode(grid, {}, {})


def test_native_trailing_obligation_requires_review():
    plan = "Check weather"
    header = plan + "\nPromise register\nVersion 1 · Proposed\n"
    start = docs.units(plan + "\nPromise register") + 1
    pos = docs.units(header) + 1

    def paragraph(text):
        return dict(paragraph=dict(elements=[dict(textRun=dict(content=text))]))

    tab = dict(
        tabId="t",
        body=dict(
            content=[
                paragraph(header + "\n"),
                dict(
                    startIndex=pos + 1,
                    endIndex=pos + 80,
                    table=native(
                        [
                            table.TIMED,
                            ["P1  Before launch\nCheck weather", "Jo ", "Report"],
                        ]
                    ),
                ),
                paragraph("\n"),
            ]
        ),
        namedRanges={
            "risk.section.3": dict(
                namedRanges=[dict(ranges=[dict(startIndex=start, endIndex=start + 1)])]
            ),
            "risk.sources.P1.L1": dict(namedRanges=[{}]),
        },
    )
    raw = dict(documentId="d", revisionId="rev", tabs=[tab])
    assert docs.Page(raw).table_rows[0]["actors"] == ["Jo"]
    tab["body"]["content"][-1] = paragraph("Also get Pat's approval.\n")
    with pytest.raises(ValueError, match="below the register"):
        docs.Page(raw)


def test_clear_native_row_keeps_later_signature_on_its_own_promise():
    rows = native(
        [
            table.TIMED,
            ["P1 L1\nInspect", "Jo", "Before experiment starts"],
            ["", "", ""],
            ["P3 L3\nReport", "Lee", "After experiment completes"],
        ]
    )
    cells = rows["tableRows"][3]["tableCells"]
    cells[1]["content"][0]["paragraph"]["elements"][0]["textRun"]["textStyle"] = {
        "link": {"url": "https://example.org/lee"}
    }
    proofs = {}
    parsed = table.decode(rows, {}, proofs)
    assert [r["id"] for r in parsed] == ["P1", "P3"]
    assert proofs == {"P3": [{"Lee": "https://example.org/lee"}, {}]}
    rows["tableRows"][2]["tableCells"][1] = cells[1]
    with pytest.raises(ValueError, match="entire row"):
        table.decode(rows, {}, {})


def test_unsigned_note_and_link_do_not_change_the_promise_or_grant_approval():
    grid = native([table.TIMED, ["P5 L1\nInspect", "Jo", "Before experiment starts"]])
    notes, proofs = {}, {}
    original = table.decode(grid, {}, proofs, notes)
    cell = grid["tableRows"][1]["tableCells"][2]
    line = deepcopy(cell["content"][0])
    run = line["paragraph"]["elements"][0]["textRun"]
    run.update(
        content="Done. Check it. 🧪\n", textStyle={"link": {"url": "https://example.org/log"}}
    )
    cell["content"].append(line)
    assert table.decode(grid, {}, proofs, notes) == original
    assert notes["P5"]["text"] == "Done. Check it. 🧪"
    assert [item["target"] for item in notes["P5"]["links"]] == ["https://example.org/log"]
    # Font changes can split a hyperlink. They do not move or retarget it.
    before = deepcopy(notes)
    second = deepcopy(run)
    run["content"], second["content"] = "Done. ", "Check it. 🧪\n"
    second["textStyle"]["bold"] = True
    line["paragraph"]["elements"].append({"textRun": second})
    assert table.decode(grid, {}, {}, notes) == original and notes == before
    second["textStyle"]["link"]["url"] += "?other"
    assert table.decode(grid, {}, {}, notes) == original and notes != before
    # Moving a link between identical lines still changes which observation it cites.
    plain = deepcopy(line)
    for element in plain["paragraph"]["elements"]:
        element["textRun"]["textStyle"].pop("link")
    cell["content"].append(plain)
    table.decode(grid, {}, {}, notes)
    before = deepcopy(notes)
    cell["content"][-2:] = [plain, line]
    table.decode(grid, {}, {}, notes)
    assert notes["P5"]["text"] == before["P5"]["text"] and notes != before
    assert not proofs and not table.author_links(grid)


def test_move_only_hidden_sources_for_unique_unchanged_lines():
    grid = native([table.TIMED, ["P3\nInspect", "Jo", "Before experiment starts"]])
    data = table.decode(grid, {"risk.sources.P3.L3": {"namedRanges": [{}]}})
    earlier = dict(plan="Plan\nCheck\nInspect", register=data)
    assert table.moved_sources(grid, earlier, "Plan\nInspect", data)[0]["clauses"] == ["L2"]
    assert table.moved_sources(grid, earlier, "Inspect\nInspect", data) == data
    explicit = native([table.TIMED, ["P3 L3\nInspect", "Jo", "Before experiment starts"]])
    assert table.moved_sources(explicit, earlier, "Plan\nInspect", data) == data


@pytest.mark.parametrize("updated", ["Plan clarified\nRef", "Plan\nRead Ref before signing."])
def test_preface_edit_moves_citation_but_replacing_its_target_is_a_separate_edit(updated):
    link = dict(field=docs.PLAN, offset=5, label="Ref", target="https://example.org/1")
    old = dict(plan="Plan\nRef", text="", author_links=[link])
    shifted = dict(link, offset=updated.index("Ref"))
    result = docs.compare_inputs(old, updated, "", [shifted])
    assert not result["document_matches"] and not result["link_fields"]
    shifted["target"] = "https://example.org/2"
    assert docs.compare_inputs(old, updated, "", [shifted])["link_fields"] == [docs.PLAN]
    assert docs.compare_inputs(old, old["plan"], "", [dict(link, offset=1)])["links_changed"]


@pytest.mark.parametrize("name", ["Jo ✓", " Jo  ✓ "])
def test_four_columns_keep_human_review_and_distinguish_both_signatures(name):
    grid = native(
        [table.SIGNATURES, ["P2 L1\nInspect", name, "Before experiment starts", "Jo · blocked"]]
    )
    cells = grid["tableRows"][1]["tableCells"]
    for i, url in [(1, "promise"), (3, "result")]:
        cells[i]["content"][0]["paragraph"]["elements"][0]["textRun"]["textStyle"] = {
            "link": {"url": url}
        }
    comment = "Review · Pressure exceeded limits. Stop and discuss."
    cells[2]["content"].append(native([[comment]])["tableRows"][0]["tableCells"][0]["content"][0])
    notes, proofs = {}, {}
    (row,) = table.decode(grid, {}, proofs, notes)
    assert row["actors"] == ["Jo"] and row["applies"] == "Before launch"
    assert notes["P2"]["text"] == comment and not table.receipt(comment, "P2", True)
    assert proofs["P2"] == [{"Jo": "promise"}, {"Result · Jo · blocked": "result"}]
    assert table.result_signatures(row, proofs["P2"][1]) == {"Jo · blocked": "result"}


@pytest.mark.parametrize("column", [0, 2])
def test_receipt_link_reused_on_an_input_requires_review(column):
    grid = native([table.TIMED, ["P1 L1\nInspect", "Jo", "Before experiment starts"]])
    cells = grid["tableRows"][1]["tableCells"]
    for index in (1, column):
        text = cells[index]["content"][0]["paragraph"]["elements"][0]["textRun"]
        text["textStyle"] = {"link": {"url": "https://example.org/receipt"}}
    proofs = {}
    assert table.decode(grid, {}, proofs)[0]["commitment"] == "Inspect"
    assert proofs["P1"][0]["Jo"] == "https://example.org/receipt"
    (author,) = table.author_links(grid)
    assert author["field"] == ("P1 promise" if column == 0 else "P1 timing")
    assert author["target"] == proofs["P1"][0]["Jo"]


@pytest.mark.parametrize(
    "before,url,after",
    [
        ("John Example", None, "John Example · Pending"),
        ("John Example · Pending", "https://example.org/signed", "John Example ✓"),
        ("John Example ✓", None, "John Example · Pending"),
    ],
)
def test_promise_status_refresh_keeps_author_name(before, url, after):
    grid = native(
        [
            table.SIGNATURES,
            ["P1 L1\nTest", before, "Before experiment starts", "John Example · Pending"],
        ]
    )
    cells = grid["tableRows"][1]["tableCells"]
    for i, cell in enumerate(cells):
        block = cell["content"][0]
        block.update(startIndex=100 * i, endIndex=100 * i + docs.units(table.value(cell)) + 1)
    rows = table.decode(grid, {})
    assert rows[0]["actors"] == ["John Example"]
    proofs = {"P1": [{"John Example": url}, {}]} if url else {}
    assert not table.display_matches(grid, rows, proofs)
    requests = table.record_links("tab", grid, 0, proofs, rows)
    text = before
    for request in requests:
        if deletion := request.get("deleteContentRange"):
            span = deletion["range"]
            text = text[: span["startIndex"] - 100] + text[span["endIndex"] - 100 :]
        if addition := request.get("insertText"):
            i = addition["location"]["index"] - 100
            text = text[:i] + addition["text"] + text[i:]
    assert text == after
    run = cells[1]["content"][0]["paragraph"]["elements"][0]["textRun"]
    run["content"] = text + "\n"
    if url:
        run["textStyle"] = {"link": {"url": url}}
    assert table.display_matches(grid, rows, proofs)
    assert table.decode(grid, {}) == rows
    assert table.record_links("tab", grid, 0, proofs, rows) == []
