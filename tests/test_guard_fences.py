"""Models write commands in fenced blocks far more often than in inline spans."""

from runbook.docs import Section
from runbook.guard import check, commands

SOURCE = Section(
    "a#0",
    "A",
    "Rollback",
    "Roll back with `kubectl rollout undo deploy/checkout`.\n"
    "Then confirm:\n\n```bash\nkubectl get pods -l app=checkout\n```\n",
)
SEEN = {"a#0": SOURCE}


def fence(body, lang="bash"):
    return f"Do this:\n\n```{lang}\n{body}\n```\n\n[a#0]"


def test_an_invented_command_in_a_fence_is_caught():
    verdict = check(fence("kubectl delete pod checkout-0 --force"), SEEN)
    assert not verdict.ok
    assert "kubectl delete pod checkout-0 --force" in " ".join(verdict.problems)


def test_a_command_copied_from_the_runbook_passes_in_a_fence():
    assert check(fence("kubectl rollout undo deploy/checkout"), SEEN).ok


def test_a_fence_with_no_language_is_read_too():
    assert not check(fence("kubectl drain node-7", lang=""), SEEN).ok


def test_tilde_fences_are_read_too():
    answer = "Do this:\n\n~~~\nkubectl drain node-7\n~~~\n\n[a#0]"
    assert not check(answer, SEEN).ok


def test_every_line_of_a_block_is_checked_not_just_the_first():
    body = "kubectl rollout undo deploy/checkout\nkubectl delete ns checkout"
    verdict = check(fence(body), SEEN)
    assert not verdict.ok
    assert "kubectl delete ns checkout" in " ".join(verdict.problems)


def test_a_command_wrapped_over_two_lines_is_compared_as_one():
    body = "kubectl rollout undo \\\n  deploy/checkout"
    assert commands(fence(body)) == ["kubectl rollout undo deploy/checkout"]
    assert check(fence(body), SEEN).ok


def test_prose_and_output_inside_a_fence_are_not_treated_as_commands():
    body = "NAME READY STATUS\ncheckout-pod Running"
    assert commands(fence(body)) == []
    assert check(fence(body), SEEN).ok


def test_an_unclosed_fence_is_still_read():
    answer = "Do this:\n\n```bash\nkubectl delete ns checkout\n\n[a#0]"
    assert not check(answer, SEEN).ok


def test_inline_spans_still_work():
    assert not check("Run `kubectl drain node-7` [a#0].", SEEN).ok
    assert check("Run `kubectl rollout undo deploy/checkout` [a#0].", SEEN).ok
