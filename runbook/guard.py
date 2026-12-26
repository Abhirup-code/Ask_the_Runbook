"""Checks an answer before anyone sees it. An on-call engineer acting on a made-up command or
threshold at 3 a.m. is worse than no answer, so the rules are strict:

1. The answer cites at least one section, as [file#n].
2. Every cited section is one the agent actually retrieved in this conversation.
3. Every number in the answer appears in the sections it cites. No invented thresholds or timings.
   A time span may be written in another unit: "60 minutes" is fine when the runbook says "1h".
4. Every command in the answer appears in the sections it cites. A made-up `kubectl delete` at
   3 a.m. is the worst thing this tool could produce, so commands are copied, never composed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from runbook.docs import Section

# The id is the file's stem and a number, and a stem is whatever the file is called. Matching
# only lowercase meant a runbook saved as Checkout-Latency.md produced [Checkout-Latency#0],
# which this did not recognise as a citation at all: a perfectly cited answer was rejected with
# "The answer cites no section", and the tool was useless to anyone who capitalises a filename.
CITATION = re.compile(r"\[(\w[\w.\- ]*#\d+)\]")
NUMBER = re.compile(r"(?<![\w.#-])\d+(?:[.,]\d+)*")
LIST_MARKER = re.compile(r"^\s*\d+[.)]\s+", re.MULTILINE)
# The digit groups match what NUMBER accepts. Without them "1,200 ms" was read as the 200 that
# followed the comma, so the answer's own 1200 had no span attached and a correct sentence was
# reported as inventing a number, while the identical sentence without the comma passed.
DURATION = re.compile(
    r"(?<![\w.#-])(\d+(?:,\d{3})*(?:\.\d+)?)(?:\s*|-)"  # "30 days" and "30-day"
    r"(ms|milliseconds?|s|secs?|seconds?|m|mins?|minutes?|h|hrs?|hours?|d|days?|w|weeks?)\b",
    re.IGNORECASE,
)
SECONDS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
CODE_SPAN = re.compile(r"`([^`\n]+)`")
# A model that is asked for a command usually writes it in a fenced block, not an inline span,
# and only inline spans were looked at. An invented `kubectl delete pod --force` inside three
# backticks walked straight past the one rule this module exists to enforce, while the same
# command on one line was caught. Every line inside a fence is now a candidate command.
CODE_FENCE = re.compile(r"^[ \t]*(?:```|~~~)[^\n]*\n(.*?)(?:^[ \t]*(?:```|~~~)|\Z)", re.MULTILINE | re.DOTALL)
# Words that make a code span a command to run, rather than a name being quoted. A bare
# `slo:sli_error:ratio_rate5m` or `checkout` is a metric or a service, and is checked as text.
COMMANDS = frozenset(
    "kubectl helm docker promtool curl git make bash sh systemctl journalctl psql ssh "
    "terraform aws gcloud az argocd flux kill pkill rm chmod chown".split()
)


@dataclass(frozen=True)
class Verdict:
    ok: bool
    cited: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def numbers(text: str) -> set[str]:
    """Numbers as written, minus citations and list markers like "2." at the start of a line."""
    text = CITATION.sub(" ", text)
    text = LIST_MARKER.sub(" ", text)
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def _unit(word: str) -> float:
    word = word.lower()
    if word.startswith("ms") or word.startswith("milli"):
        return SECONDS["ms"]
    if word.startswith("mi") or word == "m":
        return SECONDS["m"]
    return SECONDS[word[0]]


def durations(text: str) -> dict[str, set[float]]:
    """Each number that is a time span, mapped to its length in seconds ("5m" -> {"5": {300}})."""
    found: dict[str, set[float]] = {}
    for written, unit in DURATION.findall(CITATION.sub(" ", text)):
        # Keyed the way numbers() writes it, since that is what the two are compared through.
        value = written.replace(",", "")
        found.setdefault(value, set()).add(round(float(value) * _unit(unit), 3))
    return found


def _spans(text: str) -> list[str]:
    """Every piece of code in the answer: inline spans, and each line of each fenced block.

    A fence is read line by line because a block is usually several commands, and one of them
    being invented is enough. A line continued with a trailing backslash joins the next one, so
    a command split across lines is still compared as the single command it is.
    """
    found = list(CODE_SPAN.findall(text))
    for block in CODE_FENCE.findall(text):
        joined = block.replace("\\\n", " ")
        found += [line for line in joined.splitlines() if line.strip()]
    return found


# What can sit in front of a command without being one: a shell prompt, sudo and its kind, and
# a variable set for the length of the call.
PROMPT = re.compile(r"^(?:[$#%>]\s+)+")
WRAPPERS = frozenset("sudo doas env time nohup exec watch xargs".split())
ASSIGNMENT = re.compile(r"^\w+=\S*$")


def _runs_a_command(line: str) -> bool:
    """True when any part of a shell line, between its pipes and &&s, runs a known command.

    Only the first word of the line was looked at, so putting anything in front was enough to
    get past: `$ kubectl delete ns prod`, `sudo rm -rf /`, `cd / && rm -rf data`.
    """
    for part in re.split(r"&&|\|\||[;|&]", line):
        parts = part.split()
        while parts and (parts[0].lower() in WRAPPERS or ASSIGNMENT.match(parts[0]) or parts[0][0] == "-"):
            parts.pop(0)
        # A path to the tool is still the tool: /bin/rm.
        if len(parts) > 1 and parts[0].lower().rsplit("/", 1)[-1] in COMMANDS:
            return True
    return False


def _squeeze(span: str) -> str:
    return PROMPT.sub("", " ".join(span.split()))


def commands(text: str) -> list[str]:
    """Code that runs a command, with its whitespace squeezed so that `kubectl  rollout   undo`
    and `kubectl rollout undo` compare equal, and without a leading shell prompt."""
    found = []
    for span in _spans(text):
        squeezed = _squeeze(span)
        # A tool named on its own, "use `kubectl`", is a name and not something to run.
        if _runs_a_command(squeezed):
            found.append(squeezed)
    return found


def _copied(command: str, source: str) -> bool:
    """Whether the runbook has this command, whole.

    Looking for it anywhere in the text let a command be cut short, and a shorter command is a
    different one: from `rm -rf /tmp/cache/old` the guard accepted `rm -rf /tmp`, and from
    `kubectl delete pod web --dry-run=client` the version without the dry run.
    """
    for span in _spans(source):
        written = _squeeze(span)
        if written == command or written.startswith(command + " #"):  # a trailing comment
            return True
    # Commands written as plain prose, which have to end where the sentence or the line does.
    prose = CODE_SPAN.sub(" ` ", CODE_FENCE.sub("\n", source))
    whole = re.compile(rf"(?<![\w./-]){re.escape(command)}(?=[.,;:)]*(?:$|\s+[A-Z(]))")
    return any(whole.search(" ".join(line.split())) for line in prose.splitlines())


def check(answer: str, seen: dict[str, Section]) -> Verdict:
    answer = answer.strip()
    if not answer:
        return Verdict(False, problems=["The answer is empty."])
    cited = list(dict.fromkeys(CITATION.findall(answer)))
    problems = []
    if not cited:
        problems.append("The answer cites no section. Cite every claim as [file#n].")
    unseen = [c for c in cited if c not in seen]
    if unseen:
        problems.append(f"It cites sections it never retrieved: {', '.join(unseen)}.")
    sources = " ".join(seen[c].title + " " + seen[c].text for c in cited if c in seen)
    if cited and not unseen:
        source_spans = {s for spans in durations(sources).values() for s in spans}
        answer_spans = durations(answer)
        invented = sorted(
            n
            for n in numbers(answer) - numbers(sources)
            if not (answer_spans.get(n) and answer_spans[n] <= source_spans)
        )
        invented.sort(key=lambda n: (len(n), n))
        # The digits being there is not enough when they measured something else. "Under 300 ms"
        # let "under 300 seconds" through, and "over 30 days" let "over 30 hours". A number the
        # section also uses without a unit is left alone, because nothing says what it counts.
        unitless = numbers(DURATION.sub(" ", sources))
        changed = sorted(
            n
            for n, spans in answer_spans.items()
            if n in numbers(sources) and n not in unitless and not spans <= source_spans
        )
        if changed:
            problems.append(f"These times have a different unit in the cited sections: {', '.join(changed)}.")
        if invented:
            problems.append(f"These numbers are not in the cited sections: {', '.join(invented)}.")
        texts = [seen[c].text for c in cited]
        made_up = [c for c in commands(answer) if not any(_copied(c, t) for t in texts)]
        if made_up:
            problems.append(
                "These commands are not in the cited sections: "
                + ", ".join(f"`{c}`" for c in dict.fromkeys(made_up))
                + "."
            )
    return Verdict(not problems, cited, problems)
