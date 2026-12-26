"""A command cut short is a different command. The guard used to accept any piece of a real one."""

import pytest

from runbook.docs import Section
from runbook.guard import check

TEXT = """Clear it with `rm -rf /tmp/cache/old`. Try `kubectl delete pod web --dry-run=client` first.

```bash
kubectl -n shop rollout undo deployment/web   # goes back one version
helm rollback web 3 \\
  --wait
```

If that fails, run git checkout main. Then page the owner.
"""
SEEN = {"a#0": Section("a#0", "Doc", "Clean up", TEXT)}


def ok(command):
    return check(f"Run `{command}` [a#0].", SEEN).ok


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf /tmp",
        "rm -rf /tmp/cache",
        "kubectl delete pod web",
        "kubectl -n shop rollout undo",
        "helm rollback web 3",
        "git checkout",
    ],
)
def test_a_shortened_command_is_refused(command):
    assert not ok(command)


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf /tmp/cache/old",
        "kubectl delete pod web --dry-run=client",
        "kubectl -n shop rollout undo deployment/web",
        "helm rollback web 3 --wait",
        "git checkout main",
    ],
)
def test_the_whole_command_is_accepted(command):
    assert ok(command)


def test_naming_a_tool_is_not_running_it():
    assert check("Use `kubectl` for this [a#0].", SEEN).ok


@pytest.mark.parametrize(
    "command",
    [
        "$ kubectl delete ns prod",
        "sudo rm -rf /",
        "cd / && rm -rf data",
        "echo ok; kubectl delete ns prod",
        "ls | xargs rm -rf",
        "KUBECONFIG=x kubectl delete ns prod",
        "/bin/rm -rf data",
        "sudo -n rm -rf data",
    ],
)
def test_a_command_with_something_in_front_is_still_a_command(command):
    """The guard read the first word and stopped, so all of these were never checked."""
    assert not ok(command)
    assert not check(f"Do this [a#0]:\n\n```\n{command}\n```", SEEN).ok


def test_a_shell_prompt_does_not_make_a_real_command_look_invented():
    assert ok("$ rm -rf /tmp/cache/old")


def test_adding_sudo_to_a_runbook_command_is_a_change():
    assert not ok("sudo rm -rf /tmp/cache/old")


def test_ordinary_code_is_left_alone():
    assert check("Look at `slo:sli_error:ratio_rate5m > x` and `error_rate` [a#0].", SEEN).ok
