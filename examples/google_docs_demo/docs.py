"""Plain author regions and revision-fenced, native Docs edits."""

import re
from dataclasses import dataclass

from .policy import NAMES, require

UPDATE = "Risk Plan Signing"
PLAN = "Experiment plan"
EVIDENCE = "Evidence references"
REGISTER = "Promise register"
OBS = "Proposed observations"
RECORDS = "Decisions and outcomes"
NOTES = "Personal notes"
NOTICE = (
    "WORKFLOW DEMO. Participants and experiment assertions are fictional. "
    "AsExec records are real. No Gemini experiment runs and nobody contacts Epoch. "
    "Only a harmless local fixture runs."
)


PRACTICE = (
    "FICTIONAL PRACTICE. Real AsExec signatures on simulated claims. "
    "Only the local sum fixture can run. No experiment, external consent or real authorization."
)


def badge(s):
    return f"Approval version {s['version']}   /   SHA-256 prefix {s['content'][:16]}"


DRAFT = [UPDATE, PLAN, EVIDENCE, NOTES]
FULL = [UPDATE, PLAN, EVIDENCE, REGISTER, OBS, RECORDS, NOTES]


def units(text):
    return len(text.encode("utf-16-le")) // 2


def suggestions(obj):
    if isinstance(obj, dict):
        return any((key.startswith("suggested") and v) or suggestions(v) for key, v in obj.items())
    return isinstance(obj, list) and any(map(suggestions, obj))


@dataclass
class Page:
    raw: dict

    def __post_init__(self):
        require(len(self.raw["tabs"]) == 1, "Expected one tab")
        tab = self.raw["tabs"][0]
        require(not tab.get("childTabs"), "Expected one tab without subtabs")
        require(not suggestions(tab), "Resolve suggested edits before review")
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

    def _paragraph(self, block):
        require("paragraph" in block, "Ambiguous structure")
        for e in block["paragraph"]["elements"]:
            require("textRun" in e, "Unsupported non-text input")
            run = e["textRun"]
            start = len(self.text)
            self.text += run["content"]
            if link := run.get("textStyle", {}).get("link"):
                self.links.append((start, len(self.text), link.get("url")))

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
        keys = sorted(found, key=found.get)
        require(
            keys in (DRAFT, FULL) and found[UPDATE][0] == 0, "Review missing or duplicate headings"
        )
        return {k: found[k] for k in keys}

    def regions(self):
        markers = self.markers()
        regions = {
            k: (end + 1, next_start - 1)
            for (k, (_, end)), (next_start, _) in zip(
                markers.items(), list(markers.values())[1:], strict=False
            )
        }
        require(all(a <= b for a, b in regions.values()), "Review adjacent headings")
        return regions

    def wrap(self, google):
        """Keep the entire original body intact, including native tables."""
        require(self.text.strip() and not self.anchors, "Review empty or partially marked document")
        intro = f"{UPDATE}\nDraft. Awaiting extraction.\n{PRACTICE}\n{PLAN}\n"
        tail = f"\n{EVIDENCE}\nPending review.\n{NOTES}"
        require(not self.links, "Review linked inputs before adding workflow sections")
        n = len(self.text)
        return self.replace(google, [(0, 0, intro), (n, n, tail)], headings=DRAFT, wrap=True)

    def part(self, key):
        start, end = self.regions()[key]
        return self.text[start:end]

    def inputs(self):
        # Links are presentation only in generated regions. A hidden author URL
        # could change the target or evidence without changing the visible text.
        for key, (start, end) in self.regions().items():
            if key in (PLAN, REGISTER):
                require(
                    not any(a < end and b > start for a, b, _ in self.links),
                    "Review linked inputs. Use explicit, plain text in the plan and register.",
                )
        return self.part(PLAN), self.part(REGISTER) if REGISTER in self.regions() else ""

    def show_proposal(self, google, s):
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
            )
            return
        if prior:
            fields[EVIDENCE] = (
                "New evidence is required. Earlier records cover only their signed versions."
            )
        changes = [(*self.regions()[k], v) for k, v in fields.items() if v != self.part(k)]
        if changes:
            self.replace(google, changes)

    def replace(self, google, changes, *, headings=(), links=None, wrap=False):
        """Offsets in changes refer to the exact read. Preserve everything outside them."""
        requests = []
        expected = self.text
        limit = len(self.text)
        for start, end, new in sorted(changes, reverse=True):
            require(0 <= start <= end <= limit, "Invalid or overlapping document edits")
            limit = start
            require(
                not any(start < b and end > a for a, b, _ in self.tables),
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
            # Only the plan may contain tables. Its original content is never
            # rewritten during display. Account for edits above those tables.
            return (
                1
                + units(expected[:i])
                + sum(
                    extra
                    for start, end, extra in self.tables
                    if i >= end + sum(len(v) - (b - a) for a, b, v in changes if b <= start)
                )
            )

        def span(start, end):
            return dict(tabId=self.tab, startIndex=index(start), endIndex=index(end))

        positions = {}
        if headings:
            labels = (
                {}
                if wrap or not self.text
                else {k: self.text[a:b] for k, (a, b) in self.markers().items()}
            )
            # Locate generated headings using their existing paragraph positions.
            # Skip author inputs when searching for newly inserted headings.
            for k in headings:
                if k not in FULL:
                    continue
                label = labels.get(k, k)
                if k in labels:
                    old = self.markers()[k][0]
                    at = old + sum(len(v) - (b - a) for a, b, v in changes if b <= old)
                elif k in (EVIDENCE, NOTES) and wrap:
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
            pattern = (
                r"(?m)^(?:P\d+  [CL]\d+.*|[1-4]\. .*|Observed fixture results|"
                r"Step \d of 7.*|Signed records by actor)$"
            )
            for m in re.finditer(pattern, expected[: positions[NOTES][0]]):
                if self.text and positions[PLAN][1] < m.start() < positions[EVIDENCE][0]:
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
        spans = []
        for label, url in (links or {}).items():
            # A signer or John may quote a record label in an editable field.
            hits = []
            for first, last in ((EVIDENCE, REGISTER), (RECORDS, NOTES)):
                at = positions[first][1] + 1
                stop = positions[last][0] - 1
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
        try:
            if requests:
                google.batch(self.doc, self.rev, requests)
        except Exception as error:
            # A timeout may have committed. Never replay at a newer revision.
            actual = Page(google.read(self.doc))
            if actual.text != expected:
                raise ValueError("Write uncertain or revision changed. Sync again.") from error
        else:
            actual = Page(google.read(self.doc))
        require(
            actual.text == expected and actual.tab == self.tab and actual.doc == self.doc,
            "Unexpected readback. Sync again.",
        )
        for start, end, url in spans:
            require(
                any(a <= start and b >= end and u == url for a, b, u in actual.links),
                "Missing or mismatched record link",
            )
        return actual

    def edit(self, google, key, new):
        require(key in (PLAN, REGISTER, OBS), "Edit an author region")
        return self.replace(google, [(*self.regions()[key], new)])

    def render(self, google, parts, links, *, insert_register=False):
        if not self.text:
            require(REGISTER not in parts, "Missing document. Restore and review author inputs.")
            changes = [(0, 0, "\n".join([s for k, v in parts.items() for s in (k, v)] + [NOTES]))]
        else:
            self.inputs()  # A link-only edit can arrive between verification and rendering.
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
        actual = self.replace(google, changes, headings=[*parts, NOTES], links=links)
        actual.inputs()
        require({k: actual.part(k) for k in actual.regions()} == parts, "Unexpected regions")
        return actual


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
        result.append(
            dict(
                id=pid,
                clauses=clauses,
                commitment=commitment,
                actors=[]
                if names == "Unassigned"
                else [actors.get(a.strip(), a.strip()) for a in names.split("+")],
                evidence=evidence,
                applies=applies,
            )
        )
    return result
