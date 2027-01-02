"""Plain author regions and revision-fenced, native Docs edits."""

import difflib
import re
from dataclasses import dataclass

from . import history, table
from .policy import NAMES, RuleError, named_signers, require

UPDATE = "Risk Plan Signing"
PLAN = "Experiment plan"
EVIDENCE = "Evidence references"
REGISTER = "Promise register"
OBS = "Proposed observations"
RECORDS = "Decisions and outcomes"
NOTES = "Personal notes"
NOTICE = (
    "WORKFLOW DEMO. Participants and experiment assertions are fictional. "
    "AsExec records are real. No live experiment runs and nobody contacts a partner site. "
    "Only a harmless local fixture runs."
)


PRACTICE = (
    "FICTIONAL PRACTICE. Real AsExec signatures on simulated claims. "
    "The experiment only adds five numbers locally. No live testing or real authorization."
)


def review_notice(s):
    """Keep long checklists in the agent history. Surface missing duties in the Doc."""
    if not s["issues"]:
        return "Check each promise, signer and timing before accepting the register."
    if s.get("suggestions"):
        return "Review required. " + s["suggestions"][0]
    notes = list(dict.fromkeys(s["issues"]))
    missing = [row["id"] for row in s["register"] if not row["actors"]]
    labels = {f"{pid} needs an authorized signer." for pid in missing}
    notes = [v for v in notes if v not in labels]
    details = notes.copy()
    if len(" ".join(details)) > 420:
        details = [v.rstrip(".") + "." for v in notes if v.startswith("Review missing duties ")]
        details.append("Ask your agent for the open questions before accepting.")
    if missing:
        details.insert(0, "Choose signers for " + ", ".join(missing) + ".")
    return "Review required. " + " ".join(details)


def badge(s):
    return f"Approval version {s['version']}   /   SHA-256 prefix {s['content'][:16]}"


DRAFT = [UPDATE, PLAN, EVIDENCE, NOTES]
FULL = [UPDATE, PLAN, EVIDENCE, REGISTER, OBS, RECORDS, NOTES]
COMPACT = [UPDATE, PLAN, REGISTER]


def units(text):
    return len(text.encode("utf-16-le")) // 2


def activity_style(span, start, header):
    """Keep the latest action on top, with one small UTC time per entry."""

    def pt(n):
        return dict(magnitude=n, unit="PT")

    def text(a, b, **style):
        return dict(updateTextStyle=dict(range=span(a, b), textStyle=style, fields=",".join(style)))

    end = start + len(header)
    muted = dict(color=dict(rgbColor=dict(red=0.29, green=0.39, blue=0.46)))
    paragraph = dict(
        namedStyleType="NORMAL_TEXT",
        keepWithNext=False,
        pageBreakBefore=False,
        lineSpacing=108,
        spaceAbove=pt(0),
        spaceBelow=pt(1),
    )
    yield dict(
        updateParagraphStyle=dict(
            range=span(start, end), paragraphStyle=paragraph, fields=",".join(paragraph)
        )
    )
    yield text(
        start,
        end,
        bold=False,
        italic=False,
        underline=False,
        fontSize=pt(10),
        foregroundColor=dict(color=dict(rgbColor=dict(red=0.13, green=0.20, blue=0.26))),
    )
    pos = start
    for i, line in enumerate(header.splitlines()):
        if i == 0:
            yield text(pos, pos + len(line), fontSize=pt(9), foregroundColor=muted)
            yield text(pos, pos + len(line.split("   •")[0]), bold=True)
        elif re.match(r"\d\d:\d\d    ", line):
            yield text(
                pos,
                pos + 5,
                fontSize=pt(9),
                weightedFontFamily={"fontFamily": "Roboto Mono"},
                foregroundColor=muted,
            )
            if i == 1:
                yield text(pos + 9, pos + len(line), bold=True)
        pos += len(line) + 1


def suggestions(obj):
    if isinstance(obj, dict):
        return any((key.startswith("suggested") and v) or suggestions(v) for key, v in obj.items())
    return isinstance(obj, list) and any(map(suggestions, obj))


def blank(regions):
    """Google keeps an empty header after its text is deleted. Anything else needs review."""
    return all(
        "paragraph" in block
        and all(
            not e.get("textRun", {"content": "?"})["content"].strip()
            for e in block["paragraph"]["elements"]
        )
        for region in regions.values()
        for block in region.get("content", [{}])
    )


@dataclass
class Page:
    raw: dict

    def __post_init__(self):
        require(len(self.raw["tabs"]) == 1, "Expected one tab")
        tab = self.raw["tabs"][0]
        require(not tab.get("childTabs"), "Expected one tab without subtabs")
        require(not suggestions(tab), "Resolve suggested edits before review")
        for field in ("headers", "footers", "footnotes", "positionedObjects", "inlineObjects"):
            require(
                not tab.get(field) or (field in ("headers", "footers") and blank(tab[field])),
                f"Move all obligations into the document body and remove {field} before review.",
            )
        self.tab = tab["tabId"]
        self.doc = self.raw["documentId"]
        self.rev = self.raw["revisionId"]
        self.text = ""
        self.links = []
        self.tables = []
        self.anchors = {}
        for block in tab["body"]["content"]:
            if "sectionBreak" in block and not self.text:
                continue
            if "table" in block:
                start = len(self.text)
                for row in block["table"]["tableRows"]:
                    for cell in row["tableCells"]:
                        for paragraph in cell["content"]:
                            self._paragraph(paragraph)
                        self.text += " / "
                    self.text += "\n"
                # Row and cell boundaries occupy additional native Docs indices.
                self.tables.append(
                    (
                        start,
                        len(self.text),
                        block["endIndex"] - block["startIndex"] - units(self.text[start:]),
                    )
                )
            else:
                self._paragraph(block)
        require(self.text.endswith("\n"), "Missing final paragraph")
        self.text = self.text[:-1]
        offsets = {}
        if tab.get("namedRanges"):
            native = 1
            for m in re.finditer("[^\n]*\n", self.text):
                native += units(m[0])
                end = m.end() - 1
                if not any(a <= end < b for a, b, _ in self.tables):
                    offsets[native - 1 + sum(extra for _, b, extra in self.tables if b <= end)] = (
                        end
                    )
        for i, key in enumerate(FULL):
            group = (tab.get("namedRanges") or {}).get(f"risk.section.{i}")
            if not group:
                continue
            ranges = group["namedRanges"]
            require(len(ranges) == 1 and len(ranges[0]["ranges"]) == 1, "Ambiguous section marker")
            span = ranges[0]["ranges"][0]
            # A named paragraph break survives replacing all visible heading text.
            native = span["endIndex"] - 1
            require(native == span["startIndex"], "Review changed section marker")
            require(native in offsets, "Review missing section marker")
            end = offsets[native]
            if key == NOTES:
                start = end + 1
                end = self.text.find("\n", start)
                if end < 0:
                    end = len(self.text)
            else:
                start = self.text.rfind("\n", 0, end) + 1
            self.anchors[key] = (start, end)

        self.grid = None
        self.proofs = {}
        self.display_matches = True
        self.result_notes = {}
        self.standalone = list(self.anchors) == [REGISTER] or (
            not self.anchors
            and any(
                "\n" + REGISTER + "\n" + token in self.text for token in ("Version ", "Register v")
            )
            and not self.text.startswith(UPDATE + "\n")
        )
        if REGISTER in self.anchors and self.tables:
            self._register_table(tab)

    def _register_table(self, tab):
        """Map native cells to the same approval input as older text registers."""
        start, limit = self.regions()[REGISTER]
        blocks = [b for b in tab["body"]["content"] if "table" in b]
        for i, (a, b, extra) in enumerate(self.tables):
            if b <= start or a >= limit:
                continue
            require(
                self.text[start:a] in {guide + "\n" for guide in ("", *table.GUIDES)}
                and (b == limit or list(self.anchors) == COMPACT),
                "Review unexpected text in the register",
            )
            self.native_grid = blocks[i]["table"]
            rows = table.decode(
                self.native_grid, tab["namedRanges"], self.proofs, self.result_notes
            )
            self.table_rows = rows
            self.display_matches = table.display_matches(self.native_grid, rows, self.proofs)
            text = register(rows, custom=True)
            delta = len(text) - (b - start)
            shift = units(self.text[start:b]) - units(text)
            self.text = self.text[:start] + text + self.text[b:]
            self.grid = (start, start + len(text))
            self.tables[i] = (*self.grid, extra + shift)
            self.anchors = {
                k: (x + delta, y + delta) if x >= b else (x, y)
                for k, (x, y) in self.anchors.items()
            }
            self.links = [
                (x + delta, y + delta, url) if x >= b else (x, y, url)
                for x, y, url in self.links
                if x >= b or y <= start
            ]
            require(i == len(self.tables) - 1, "Review unexpected table after register")
            return

    def _paragraph(self, block):
        require("paragraph" in block, "Ambiguous structure")
        for e in block["paragraph"]["elements"]:
            require("textRun" in e, "Unsupported non-text input")
            run = e["textRun"]
            start = len(self.text)
            self.text += run["content"]
            if link := run.get("textStyle", {}).get("link"):
                self.links.append((start, len(self.text), link.get("url") or link))

    def index(self, offset):
        return (
            1
            + units(self.text[:offset])
            + sum(extra for _, end, extra in self.tables if offset >= end)
        )

    def markers(self):
        if self.anchors:
            found = self.anchors
        else:
            # Compatibility with existing unmarked drafts and saved readbacks.
            legacy = {
                "Workflow demo": UPDATE,
                "5. Evidence references": EVIDENCE,
                "6. Promise register": REGISTER,
                "7. Decisions and outcomes": RECORDS,
            }
            matches = list(
                re.finditer(
                    "(?m)^(?:" + "|".join(map(re.escape, [*FULL, *legacy])) + ")$",
                    self.text,
                )
            )
            require(
                len({legacy.get(m[0], m[0]) for m in matches}) == len(matches),
                "Review duplicate headings",
            )
            found = {legacy.get(m[0], m[0]): (m.start(), m.end()) for m in matches}
        if self.standalone:
            require(REGISTER in found, "Missing promise register")
            return {REGISTER: found[REGISTER]}
        keys = sorted(found, key=found.get)
        require(
            keys in (DRAFT, FULL, COMPACT) and found[UPDATE][0] == 0,
            "Review missing or duplicate headings",
        )
        return {k: found[k] for k in keys}

    def regions(self):
        markers = self.markers()
        if self.standalone:
            first, last = markers[REGISTER]
            grid = self.grid
            if grid is None:
                if self.tables and self.tables[-1][0] > last:
                    start, end, _ = self.tables[-1]
                    start -= 1
                    for legend in table.GUIDES:
                        if self.text[:start].endswith(legend):
                            start -= len(legend)
                    grid = start, end
                else:
                    match = re.search(r"(?m)^(?:P\d+  |No clear duties)", self.text[last + 1 :])
                    require(match, "Restore the missing promise table")
                    grid = last + 1 + match.start(), len(self.text)
            require(0 < first and last + 1 < grid[0], "Review promise section boundaries")
            require(
                not self.text[grid[1] :].strip(),
                "Review text below the register. Move new obligations into the plan or table.",
            )
            return {PLAN: (0, first - 1), UPDATE: (last + 1, grid[0] - 1), REGISTER: grid}
        regions = {
            k: (end + 1, next_start - 1)
            for (k, (_, end)), (next_start, _) in zip(
                markers.items(), list(markers.values())[1:], strict=False
            )
        }
        if list(markers) == COMPACT:
            regions[REGISTER] = self.grid or (markers[REGISTER][1] + 1, len(self.text))
        require(all(a <= b for a, b in regions.values()), "Review adjacent headings")
        return regions

    def unmarked_plan(self, *, rebuild=False):
        """Read the original body without writing workflow fields during review."""
        start = 0
        if rebuild:
            require(
                (set(self.anchors) == {PLAN} and self.anchors[PLAN][0] == 0)
                or (
                    set(self.anchors) == {UPDATE, PLAN}
                    and self.anchors[UPDATE][0] == 0
                    and self.anchors[UPDATE][1] + 1 < self.anchors[PLAN][0]
                ),
                "Expected only the workflow header and plan",
            )
            start = self.anchors[PLAN][1] + 1
        require(self.text[start:].strip(), "Review empty plan")
        return self.text[start:]

    def author_links(self, *, unmarked=False, fields=(PLAN, REGISTER)):
        """Bind destinations and positions without opening links or signing generated receipts."""
        if unmarked:
            start = self.anchors[PLAN][1] + 1 if PLAN in self.anchors else 0
            regions = {PLAN: (start, len(self.text))}
        else:
            regions = self.regions()
        result = []
        for field in fields:
            if field not in regions:
                continue
            if field == REGISTER and self.grid:
                result.extend(table.author_links(self.native_grid))
                continue
            start, end = regions[field]
            for a, b, target in self.links:
                left, right = max(start, a), min(end, b)
                if left < right:
                    table.add_link(result, field, left - start, self.text[left:right], target)
        return result

    def observations(self):
        """The shared report follows the run. Its links are separate from plan approval."""
        return dict(observations=self.part(OBS), observation_links=self.author_links(fields=(OBS,)))

    def compare(self, snapshot):
        """Compare only author inputs to a snapshot. Native verification authenticates it."""
        require(
            self.doc == snapshot["doc"] and self.tab == snapshot["tab"], "Wrong document or tab"
        )
        return compare_inputs(snapshot, *self.inputs(), self.author_links())

    def matches(self, snapshot):
        return self.compare(snapshot)["document_matches"]

    def part(self, key):
        if key == RECORDS and self.standalone:
            return self.part(UPDATE)
        if key == OBS and (self.standalone or list(self.markers()) == COMPACT):
            return "—"
        start, end = self.regions()[key]
        return self.text[start:end]

    def inputs(self):
        return self.part(PLAN), self.part(REGISTER) if REGISTER in self.regions() else ""

    def show_proposal(
        self, google, s, *, unmarked=False, clone=False, reextract=False, activity_header=None
    ):
        """Invalidate the old display without replacing even a malformed author row."""
        status = "Review required" if s["issues"] else "Awaiting author review"
        header = f"{badge(s)}\n{status}. No approval for this proposal.\n{NOTICE}"
        if s["scenario_setup"]["requested_contact"] in ("unknown", "practice"):
            header = f"{badge(s)}\n{status}. No approval for this proposal.\n{PRACTICE}"
        elif not s["previous"]:
            header = "Step 2 of 7   /   Proposed promises\n" + header
        prior = bool(s["previous"])
        fields = {
            UPDATE: header,
            RECORDS: "\n".join(
                [
                    "Earlier approvals are stale. No launch."
                    if prior
                    else "Proposed only. No requests or approvals.",
                    *s["issues"],
                    s["proposal"]["summary"],
                    *s.get("suggestions", []),
                ]
            ),
        }
        if unmarked or self.standalone:
            require(activity_header, "Review the register history")
            header = activity_header
        if unmarked:
            end = len(self.text)
            tail = "\n".join(["", REGISTER, header, s["text"]])
            changes = [(end, end, tail)]
            if PLAN in self.anchors:
                changes.append((0, self.anchors[PLAN][1] + 1, ""))
            actual = self.replace(
                google,
                changes,
                headings=[REGISTER],
                wrap=True,
                grid_text=s["text"],
                activity_header=header,
            )
            require(actual.matches(s), "Unexpected proposal readback")
            return
        if reextract:
            fields[REGISTER] = s["text"]
        if clone:
            fields[PLAN] = s["plan"]
        if REGISTER not in self.regions():
            self.render(
                google,
                {
                    UPDATE: header,
                    PLAN: s["plan"],
                    EVIDENCE: self.part(EVIDENCE),
                    REGISTER: s["text"],
                    OBS: "—",
                    RECORDS: fields[RECORDS],
                },
                {},
                insert_register=True,
                author_links=s.get("author_links", []),
            )
            return
        if prior:
            fields[EVIDENCE] = (
                "New evidence is required. Earlier records cover only their signed versions."
            )
        if self.standalone or list(self.markers()) == COMPACT:
            fields = {UPDATE: header}
            if reextract:
                fields[REGISTER] = s["text"]
            if clone:
                fields[PLAN] = s["plan"]
            if not self.standalone and s.get("suggestions"):
                fields[UPDATE] += "\n" + "\n".join(s["suggestions"])
        changes = [(*self.regions()[k], v) for k, v in fields.items() if v != self.part(k)]
        sources = None
        if self.grid and not reextract and named_signers(s) and self.part(REGISTER) != s["text"]:
            sources = s["register"]
        if changes or self.proofs or sources or not self.display_matches:
            actual = self.replace(
                google,
                changes,
                grid_text=s["text"] if reextract else None,
                proofs={},
                sources=sources,
                activity_header=activity_header,
            )
            require(actual.matches(s), "Author inputs changed. Sync for review.")

    def replace(
        self,
        google,
        changes,
        *,
        headings=(),
        links=None,
        wrap=False,
        grid_text=None,
        proofs=None,
        sources=None,
        activity_header=None,
    ):
        """Offsets in changes refer to the exact read. Preserve everything outside them."""
        requests = []
        expected = self.text
        replaced = None
        if self.grid:
            left, right = self.grid
            for i, (start, end, new) in enumerate(changes):
                if start < right and end > left:
                    require(
                        not self.result_notes and not table.author_links(self.native_grid),
                        "Edit the native cells directly to preserve notes and author links.",
                    )
                    require(
                        left <= start <= end <= right and not replaced,
                        "Review overlapping table edits",
                    )
                    grid_text = self.text[left:start] + new + self.text[end:right]
                    changes[i] = (left, right, grid_text)
                    replaced = self.grid
        limit = len(self.text)
        for start, end, new in sorted(changes, reverse=True):
            require(0 <= start <= end <= limit, "Invalid or overlapping document edits")
            limit = start
            require(
                not any(start < b and end > a and (a, b) != replaced for a, b, _ in self.tables),
                "Cannot replace a native table",
            )
            native_start = self.index(start)
            if end > start:
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "tabId": self.tab,
                                "startIndex": native_start,
                                "endIndex": self.index(end),
                            }
                        }
                    }
                )
            if new:
                requests.append(
                    {
                        "insertText": {
                            "location": {"tabId": self.tab, "index": native_start},
                            "text": new,
                        }
                    }
                )
            expected = expected[:start] + new + expected[end:]

        def index(i):
            # Native tables take additional index space. Account for edits above them.
            return (
                1
                + units(expected[:i])
                + sum(
                    extra
                    for start, end, extra in self.tables
                    if (start, end) != replaced
                    and i >= end + sum(len(v) - (b - a) for a, b, v in changes if b <= start)
                )
            )

        def span(start, end):
            return dict(tabId=self.tab, startIndex=index(start), endIndex=index(end))

        positions = {}
        if headings:
            markers = self.anchors if wrap or not self.text else self.markers()
            labels = {k: self.text[a:b] for k, (a, b) in markers.items()}
            # Locate generated headings using their existing paragraph positions.
            # Skip author inputs when searching for newly inserted headings.
            for k in headings:
                if k not in FULL:
                    continue
                label = labels.get(k, k)
                if k in labels:
                    old = markers[k][0]
                    at = old + sum(len(v) - (b - a) for a, b, v in changes if b <= old)
                elif k in (EVIDENCE, REGISTER, NOTES) and wrap:
                    at = expected.rindex("\n" + k) + 1
                else:
                    start = (
                        positions.get(EVIDENCE, (0, 0))[1] if k in (REGISTER, OBS, RECORDS) else 0
                    )
                    marker = re.compile("^" + re.escape(label) + "$", re.M).search(expected, start)
                    require(marker, "Missing generated heading")
                    at = marker.start()
                end = at + len(label)
                require(expected[at:end] == label, "Review moved heading")
                positions[k] = (at, end)
                if k not in self.anchors:
                    pos = at - 1 if k == NOTES else end
                    requests.append(
                        {
                            "createNamedRange": dict(
                                name=f"risk.section.{FULL.index(k)}", range=span(pos, pos + 1)
                            )
                        }
                    )
                if k == REGISTER and k not in labels:
                    requests.append(
                        dict(
                            updateParagraphStyle=dict(
                                range=span(at, end),
                                paragraphStyle=dict(pageBreakBefore=True, keepWithNext=True),
                                fields="pageBreakBefore,keepWithNext",
                            )
                        )
                    )
                if k not in labels:
                    requests.append(
                        {
                            "updateParagraphStyle": dict(
                                range=span(at, end),
                                paragraphStyle={"namedStyleType": "HEADING_2"},
                                fields="namedStyleType",
                            )
                        }
                    )
            # Inserting evidence above a page-breaking heading inherits its style in Docs.
            if EVIDENCE in positions and REGISTER in positions:
                first = positions[EVIDENCE][1] + 1
                last = positions[REGISTER][0] - 1
                if first < last:
                    requests.append(
                        dict(
                            updateParagraphStyle=dict(
                                range=span(first, last),
                                paragraphStyle=dict(
                                    namedStyleType="NORMAL_TEXT",
                                    pageBreakBefore=False,
                                    keepWithNext=False,
                                ),
                                fields="namedStyleType,pageBreakBefore,keepWithNext",
                            )
                        )
                    )
            pattern = (
                r"(?m)^(?:P\d+  [CL]\d+.*|[1-4]\. .*|Observed fixture results|"
                r"Step \d of 7.*|Signed records by actor)$"
            )
            for m in re.finditer(
                pattern,
                expected[: positions.get(NOTES, (len(expected),))[0]] if PLAN in positions else "",
            ):
                if (
                    REGISTER in positions
                    and positions[REGISTER][1] < m.start() < positions.get(OBS, (len(expected),))[0]
                ):
                    continue
                if (
                    self.text
                    and positions[PLAN][1]
                    < m.start()
                    < positions.get(EVIDENCE, positions.get(REGISTER))[0]
                ):
                    continue
                r = span(*m.span())
                requests.append(
                    {"updateTextStyle": dict(range=r, textStyle={"bold": True}, fields="bold")}
                )
                style = dict(keepWithNext=True, spaceAbove={"magnitude": 6, "unit": "PT"})
                requests.append(
                    {
                        "updateParagraphStyle": dict(
                            range=r, paragraphStyle=style, fields="keepWithNext,spaceAbove"
                        )
                    }
                )
        if activity_header:
            if wrap:
                at = positions[REGISTER][1] + 1
            else:
                old = self.regions()[UPDATE][0]
                at = old + sum(len(v) - (b - a) for a, b, v in changes if b <= old)
            require(
                expected[at : at + len(activity_header)] == activity_header,
                "Review register history position",
            )
            requests.extend(activity_style(span, at, activity_header))
        spans = []
        for label, url in (links or {}).items():
            # A signer or John may quote a record label in an editable field.
            hits = []
            ranges = (
                [
                    (positions[first][1] + 1, positions[last][0] - 1)
                    for first, last in ((EVIDENCE, REGISTER), (RECORDS, NOTES))
                ]
                if not self.standalone
                else [(self.regions()[UPDATE][0], self.regions()[UPDATE][0] + len(changes[0][2]))]
            )
            for at, stop in ranges:
                # A person's full name can end with another signer's name.
                pattern = r"(?:^|[•/] +)(" + re.escape(label) + r")(?= +[•/]|$)"
                hits.extend(at + m.start(1) for m in re.finditer(pattern, expected[at:stop], re.M))
            require(len(hits) == 1, "Ambiguous record label")
            start = hits[0]
            end = start + len(label)
            spans.append((start, end, url))
            requests.append(
                {
                    "updateTextStyle": {
                        "range": span(start, end),
                        "textStyle": {"link": {"url": url}},
                        "fields": "link",
                    }
                }
            )
        if self.grid and not replaced and proofs is not None:
            start = self.grid[0]
            at = start + sum(len(v) - (b - a) for a, b, v in changes if b <= start)
            delta = index(at) - self.index(start)
            if sources is not None:
                requests[:0] = table.source_requests(self.raw["tabs"][0], self.table_rows, sources)
                expected = (
                    expected[:at]
                    + register(sources, custom=True)
                    + expected[at + self.grid[1] - start :]
                )
            if self.proofs != proofs or not self.display_matches:
                requests.extend(
                    table.record_links(self.tab, self.native_grid, delta, proofs, self.table_rows)
                )
            if table.headers(self.native_grid) == table.LEGACY_TIMED:
                block = next(
                    b
                    for b in self.raw["tabs"][0]["body"]["content"]
                    if b.get("table") is self.native_grid
                )
                loc = dict(tabId=self.tab, index=block["startIndex"] + delta)
                requests.append(
                    dict(
                        deleteTableColumn=dict(
                            tableCellLocation=dict(
                                tableStartLocation=loc, rowIndex=0, columnIndex=2
                            )
                        )
                    )
                )
        if grid_text and grid_text.startswith("P"):
            if wrap and headings == [REGISTER]:
                at = len(expected) - len(grid_text)
            elif REGISTER in positions:
                at = positions[REGISTER][1] + 1
            else:
                old = self.regions()[REGISTER][0]
                at = old + sum(len(v) - (b - a) for a, b, v in changes if b <= old)
            require(expected[at : at + len(grid_text)] == grid_text, "Unexpected register position")
            try:
                rows = parse_register(grid_text, custom=True)
            except ValueError:
                if not replaced:
                    raise
            else:
                requests.extend(
                    table.format_requests(
                        self.tab,
                        index(at),
                        index(at + len(grid_text)),
                        rows,
                        self.raw["tabs"][0].get("documentStyle", {}),
                        guide=not (self.standalone or activity_header),
                    )
                )
        try:
            if requests:
                history.note("Doc write", doc=self.doc, revision=self.rev, requests=requests)
                google.batch(self.doc, self.rev, requests)
        except Exception as error:
            # A timeout may have committed. Never replay at a newer revision.
            actual = Page(google.read(self.doc))
            if actual.text != expected:
                raise ValueError("Write uncertain or revision changed. Sync again.") from error
        else:
            actual = Page(google.read(self.doc))
        history.note("Doc readback", document=actual.raw)
        require(
            actual.text == expected and actual.tab == self.tab and actual.doc == self.doc,
            "Unexpected readback. Sync again.",
        )
        if self.grid and not replaced and proofs is not None:
            require(
                actual.proofs == proofs and actual.display_matches,
                "Mismatched promise or evidence links",
            )
            require(actual.result_notes == self.result_notes, "Result notes changed. Read again.")
        for start, end, url in spans:
            require(
                any(a <= start and b >= end and u == url for a, b, u in actual.links),
                "Missing or mismatched record link",
            )
        return actual

    def update_status(self, google, header, links=None, proofs=None):
        start, end = self.regions()[UPDATE]
        has_links = any(a < end and b > start for a, b, _ in self.links)
        if (
            header == self.part(UPDATE)
            and not links
            and not has_links
            and proofs == self.proofs
            and self.display_matches
        ):
            return self
        actual = self.replace(
            google,
            [(start, end, header)],
            links=links,
            proofs=proofs,
            activity_header=header if self.standalone else None,
        )
        require(
            actual.inputs() == self.inputs() and actual.author_links() == self.author_links(),
            "Author inputs changed. Sync for review.",
        )
        return actual

    def add_results(self, google, additions, *, append=False):
        """Insert reviewed lines below the timing. Keep existing text and references intact."""
        require(self.grid, "Use the native Evidence column")
        expected = self.result_notes.copy()
        requests = []
        for row in reversed(table.populated(self.native_grid)[1:]):
            cells = row["tableCells"]
            pid = table.value(cells[0]).split()[0]
            if pid not in additions:
                continue
            text = additions[pid].strip()
            require(text and "\r" not in text, f"Review empty or invalid lines in {pid}")
            prior = expected.get(pid, dict(text="", links=[]))
            lines = [prior["text"], text] if append else [text, prior["text"]]
            expected[pid] = dict(text="\n".join(lines).strip(), links=prior["links"])
            blocks = cells[2]["content"]
            at = blocks[-1 if append else 0]["endIndex"] - 1
            # An author may have left blank paragraphs above a note. Keep them
            # above the inserted outcome, outside the supplied evidence text.
            if not append:
                for block in blocks[1:]:
                    if table.value({"content": [block]}).strip():
                        break
                    at = block["endIndex"] - 1
            requests.append(
                dict(insertText=dict(location=dict(tabId=self.tab, index=at), text="\n" + text))
            )
        require(len(requests) == len(additions), "Unknown promise in proposed results")
        if not requests:
            return self
        history.note("Doc write", doc=self.doc, revision=self.rev, requests=requests)
        try:
            google.batch(self.doc, self.rev, requests)
        except Exception:
            # A timed-out write may already have landed. Reconcile, never replay.
            pass
        actual = Page(google.read(self.doc))
        history.note("Doc readback", document=actual.raw)
        require(
            actual.doc == self.doc
            and actual.tab == self.tab
            and actual.inputs() == self.inputs()
            and actual.author_links() == self.author_links()
            and actual.result_notes == expected,
            "Evidence write uncertain or changed. Read again before continuing.",
        )
        return actual

    def edit(self, google, key, new):
        require(key in (PLAN, REGISTER, OBS), "Edit an author region")
        return self.replace(google, [(*self.regions()[key], new)])

    def render(self, google, parts, links, *, insert_register=False, proofs=None, author_links=()):
        if not self.text:
            require(REGISTER not in parts, "Missing document. Restore and review author inputs.")
            changes = [(0, 0, "\n".join([s for k, v in parts.items() for s in (k, v)] + [NOTES]))]
        else:
            require(
                self.author_links() == list(author_links), "Author links changed. Sync for review."
            )
            regions = self.regions()
            # Insert the register with the generated evidence paragraph. Two separate
            # inserts would share an offset if the author had cleared that paragraph.
            fields = parts.copy()
            if REGISTER not in regions and REGISTER in parts:
                require(insert_register, "Register removed. Restore and review author inputs.")
                fields[EVIDENCE] += "".join(
                    "\n" + k + "\n" + parts[k] for k in (REGISTER, OBS, RECORDS)
                )
            changes = []
            for k, v in fields.items():
                if k in regions:
                    if k in (PLAN, REGISTER, OBS):
                        require(self.part(k) == v, "Author edits require sync")
                    elif self.part(k) != v:
                        changes.append((*regions[k], v))
            if list(self.markers()) == COMPACT:
                before = self.markers()[REGISTER][0]
                after = regions[REGISTER][1]
                changes.extend(
                    [
                        (before, before, f"{EVIDENCE}\n{parts[EVIDENCE]}\n"),
                        (
                            after,
                            after,
                            "\n" + "\n".join([OBS, parts[OBS], RECORDS, parts[RECORDS], NOTES]),
                        ),
                    ]
                )
        actual = self.replace(
            google,
            changes,
            headings=[*parts, NOTES],
            links=links,
            proofs=proofs,
            grid_text=parts.get(REGISTER)
            if insert_register and REGISTER not in self.regions()
            else None,
        )
        require(
            actual.author_links() == list(author_links), "Author links changed during rendering"
        )
        if self.text and OBS in self.regions():
            require(
                actual.observations() == self.observations(), "Observations changed. Review again."
            )
        require({k: actual.part(k) for k in actual.regions()} == parts, "Unexpected regions")
        return actual


def compare_inputs(snapshot, plan, text, links):
    previous = snapshot.get("author_links", [])
    # Explain shifts of intact citations as plan edits. The full positions still
    # participate in the signed snapshot and the exact document comparison.
    aligned = previous
    if previous != links and snapshot["plan"] != plan and previous:
        before, after = snapshot["plan"].splitlines(True), plan.splitlines(True)
        shifts = {}
        for a, b, size in difflib.SequenceMatcher(None, before, after).get_matching_blocks():
            left = sum(map(len, before[:a]))
            right = left + sum(map(len, before[a : a + size]))
            shifts[left, right] = sum(map(len, after[:b])) - left
        aligned = []
        for item in previous:
            if item["field"] == PLAN:
                at = item["offset"]
                label = item["label"]
                # A unique citation can move within a sentence as its wording changes.
                if snapshot["plan"].count(label) == plan.count(label) == 1:
                    aligned.append(dict(item, offset=plan.index(label)))
                    continue
                for (start, end), delta in shifts.items():
                    if start <= at and at + len(item["label"]) <= end:
                        item = dict(item, offset=at + delta)
                        break
            aligned.append(item)
    fields = list(
        dict.fromkeys(
            item["field"] for item in aligned + links if item not in aligned or item not in links
        )
    )
    changed = changed_promises(snapshot["text"], text)
    for field in fields:
        pid = field.split()[0]
        if re.fullmatch(r"P\d+", pid) and pid not in changed:
            changed.append(pid)
    return dict(
        document_matches=plan == snapshot["plan"]
        and text == snapshot["text"]
        and links == previous,
        changed_promises=changed,
        links_changed=links != aligned,
        link_fields=fields,
    )


def changed_promises(before, after):
    """Explain differences. The complete signed bytes remain the approval boundary."""
    if before == after:
        return []

    def grouped(text):
        result = {}
        for row in parse_register(text, custom=True):
            result.setdefault(row["id"], []).append(row)
        return result

    try:
        old, new = grouped(before), grouped(after)
    except ValueError:
        return ["register"]
    return [pid for pid in old | new if old.get(pid) != new.get(pid)] or ["register"]


def register(rows, *, custom=False):
    lines = []
    for p in rows:
        actors = " + ".join((a if custom else NAMES.get(a, a)) for a in p["actors"]) or "Unassigned"
        lines.extend(
            [
                f"{p['id']}  {' '.join(p['clauses'])}  |  {p['commitment']}",
                f"{actors}  |  {p['evidence']}  |  {p['applies']}",
            ]
        )
    return "\n".join(lines)


def parse_register(text, *, custom=False):
    actors = {} if custom else {v: k for k, v in NAMES.items()}
    if not custom:
        actors["Authorized partner representative"] = "external"
    lines = text.splitlines()
    require(
        len(lines) % 2 == 0 and all(line.count("|") == i % 2 + 1 for i, line in enumerate(lines)),
        "Use one line for the ID, clauses and duty. Put signers, evidence and applicability below.",
    )
    result = []
    for first, second in zip(lines[::2], lines[1::2], strict=True):
        source, commitment = map(str.strip, first.split("|"))
        pid, *clauses = source.split()
        names, evidence, applies = map(str.strip, second.split("|"))
        signers = [] if names == "Unassigned" else [a.strip() for a in names.split("+")]
        if not custom:
            for name in signers:
                if name in NAMES:
                    raise RuleError(f"Use the full signer name {NAMES[name]} for {pid}")
        result.append(
            dict(
                id=pid,
                clauses=clauses,
                commitment=commitment,
                actors=[actors.get(name, name) for name in signers],
                evidence=evidence,
                applies=applies,
            )
        )
    return result
