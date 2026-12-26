"""Plain author regions and revision-fenced, native Docs edits."""

import re
from dataclasses import dataclass

from .policy import NAMES, require

UPDATE = "Workflow demo"
PLAN = "Experiment plan"
EVIDENCE = "5. Evidence references"
REGISTER = "6. Promise register"
OBS = "Proposed observations"
RECORDS = "7. Decisions and outcomes"
NOTES = "Personal notes"
NOTICE = (
    "WORKFLOW DEMO. Participants and experiment assertions are fictional. "
    "AsExec records are real. No Gemini experiment runs and nobody contacts Epoch. "
    "Only a harmless local fixture runs."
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
        require(not suggestions(tab), "Resolve suggested edits before review")
        self.tab = tab["tabId"]
        self.doc = self.raw["documentId"]
        self.rev = self.raw["revisionId"]
        self.text = ""
        self.links = []
        for block in tab["body"]["content"]:
            if "sectionBreak" in block and not self.text:
                continue
            require("paragraph" in block, "Ambiguous structure")
            for e in block["paragraph"]["elements"]:
                require("textRun" in e, "Unsupported non-text input")
                run = e["textRun"]
                start = len(self.text)
                self.text += run["content"]
                if link := run.get("textStyle", {}).get("link"):
                    self.links.append((start, len(self.text), link.get("url")))
        require(self.text.endswith("\n"), "Missing final paragraph")
        self.text = self.text[:-1]

    def regions(self):
        matches = list(re.finditer("(?m)^(?:" + "|".join(map(re.escape, FULL)) + ")$", self.text))
        require([m[0] for m in matches] in (DRAFT, FULL), "Review missing or duplicate headings")
        regions = {
            m[0]: (m.end() + 1, n.start() - 1) for m, n in zip(matches, matches[1:], strict=False)
        }
        require(all(a <= b for a, b in regions.values()), "Review adjacent headings")
        return regions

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
        status = "Review required" if s["issues"] else "Awaiting John's review"
        header = f"{badge(s)}\n{status}. No approval for this proposal.\n{NOTICE}"
        fields = {UPDATE: header}
        if REGISTER in self.regions():
            fields[EVIDENCE] = (
                "New evidence is required. Earlier records cover only their signed versions."
            )
            fields[RECORDS] = "\n".join(
                ["Previous approvals are stale. No launch.", *s["issues"], s["proposal"]["summary"]]
            )
        changes = [(*self.regions()[k], v) for k, v in fields.items() if v != self.part(k)]
        if changes:
            self.replace(google, changes)

    def replace(self, google, changes, *, headings=(), links=None):
        """Offsets in changes refer to the exact read. Preserve everything outside them."""
        requests = []
        expected = self.text
        limit = len(self.text)
        for start, end, new in sorted(changes, reverse=True):
            require(0 <= start <= end <= limit, "Invalid or overlapping document edits")
            limit = start
            index = 1 + units(self.text[:start])
            if end > start:
                requests.append(
                    {
                        "deleteContentRange": {
                            "range": {
                                "tabId": self.tab,
                                "startIndex": index,
                                "endIndex": 1 + units(self.text[:end]),
                            }
                        }
                    }
                )
            if new:
                requests.append(
                    {"insertText": {"location": {"tabId": self.tab, "index": index}, "text": new}}
                )
            expected = expected[:start] + new + expected[end:]

        def span(start, end):
            return dict(
                tabId=self.tab,
                startIndex=1 + units(expected[:start]),
                endIndex=1 + units(expected[:end]),
            )

        for heading in headings:
            for m in re.finditer("^" + re.escape(heading) + "$", expected, re.M):
                requests.append(
                    {
                        "updateParagraphStyle": {
                            "range": span(*m.span()),
                            "paragraphStyle": {"namedStyleType": "HEADING_2"},
                            "fields": "namedStyleType",
                        }
                    }
                )
        if headings:
            # Keep a promise with its signer line and distinguish it from the next entry.
            pattern = (
                r"(?m)^(?:P\d+  C\d+.*|[1-4]\. .*|8\. Observed fixture results|"
                r"Step \d of 7.*|Signed records by actor)$"
            )
            for m in re.finditer(pattern, expected[: expected.index("\n" + NOTES)]):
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
            positions = []
            for first, last in ((EVIDENCE, REGISTER), (RECORDS, NOTES)):
                at = expected.index("\n" + first + "\n")
                stop = (
                    expected.index("\n" + last + "\n")
                    if last != NOTES
                    else expected.index("\n" + NOTES)
                )
                positions += [
                    at + m.start() for m in re.finditer(re.escape(label), expected[at:stop])
                ]
            require(len(positions) == 1, "Ambiguous record label")
            start = positions[0]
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
        actual = self.replace(google, changes, headings=FULL, links=links)
        actual.inputs()
        require({k: actual.part(k) for k in actual.regions()} == parts, "Unexpected regions")
        return actual


def register(rows):
    lines = []
    for p in rows:
        actors = " + ".join(NAMES[a] for a in p["actors"])
        lines.extend(
            [
                f"{p['id']}  {' '.join(p['clauses'])}  |  {p['commitment']}",
                f"{actors}  |  {p['evidence']}  |  {p['applies']}",
            ]
        )
    return "\n".join(lines)


def parse_register(text):
    actors = {v: k for k, v in NAMES.items()}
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
                actors=[actors.get(a.strip(), a.strip()) for a in names.split("+")],
                evidence=evidence,
                applies=applies,
            )
        )
    return result
