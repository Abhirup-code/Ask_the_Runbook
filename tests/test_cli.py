import json

from runbook.__main__ import main
from runbook.llm import LLMError
from tests.fakes import ScriptedLLM, read, say, search


def test_search_prints_ranked_sections(capsys):
    assert main(["search", "rollback a bad deploy"]) == 0
    assert "[checkout-" in capsys.readouterr().out


def test_search_shows_why_a_section_matched(capsys):
    assert main(["search", "chaos switch left on", "-k", "1", "--why"]) == 0
    out = capsys.readouterr().out
    assert out.count("[checkout-") == 1  # -k 1 means one result
    assert "CHAOS SWITCH LEFT" in out


def test_search_says_so_when_nothing_matches(capsys):
    assert main(["search", "kafka consumer lag"]) == 1
    assert "Nothing matched" in capsys.readouterr().out


def test_eval_passes_and_fails_on_the_threshold(capsys):
    assert main(["eval"]) == 0
    out = capsys.readouterr().out
    assert "Retrieval hit@3:" in out and "Guard: 15/15" in out
    # 1.0 is the top of the range and above what retrieval actually scores, so it fails.
    assert main(["eval", "--min", "1"]) == 1


def test_eval_fails_when_the_guard_gets_one_wrong(tmp_path, capsys):
    cases = tmp_path / "g.jsonl"
    cases.write_text('{"expect": "pass", "seen": ["slos#0"], "answer": "It is 99.99% [slos#0]."}\n')
    assert main(["eval", "--guard-cases", str(cases)]) == 1
    assert "Guard: 0/1" in capsys.readouterr().out


def test_ask_prints_the_answer_sources_and_trace(capsys):
    llm = ScriptedLLM(
        search("burn rate"), read("slos#1"), say("14.4 uses the budget in about 2 days [slos#1].")
    )
    assert main(["ask", "What is 14.4?", "--trace"], llm=llm) == 0
    out = capsys.readouterr().out
    assert "tool: search_docs" in out
    assert "Sources:\n  [slos#1]" in out


def test_ask_without_an_answer_points_to_sections(capsys):
    llm = ScriptedLLM(search("kafka"), say("NOT_FOUND"), say("NOT_FOUND"))
    assert main(["ask", "How do I fix Kafka lag?"], llm=llm) == 1
    assert "couldn't answer" in capsys.readouterr().out


def test_ask_explains_when_ollama_is_down(capsys):
    class Down:
        def chat(self, messages, tools):
            raise LLMError("Could not reach Ollama")

    assert main(["ask", "What is the availability objective?"], llm=Down()) == 2
    assert "Could not reach Ollama" in capsys.readouterr().err


def test_an_empty_docs_folder_is_an_error(tmp_path, capsys):
    assert main(["--docs", str(tmp_path), "search", "x"]) == 2
    assert "No Markdown sections" in capsys.readouterr().err


def test_ask_passes_the_timeout_to_ollama(monkeypatch, capsys):
    seen = {}

    class Recording:
        def __init__(self, url, model, timeout):
            seen.update(url=url, model=model, timeout=timeout)

        def chat(self, messages, tools):
            return say("NOT_FOUND")

    monkeypatch.setattr("runbook.__main__.Ollama", Recording)
    main(["ask", "anything", "--timeout", "600", "--model", "qwen2.5:3b"])
    assert seen["timeout"] == 600 and seen["model"] == "qwen2.5:3b"


def test_ask_json_prints_the_answer_and_its_sources(capsys):
    llm = ScriptedLLM(read("slos#1"), say("14.4 uses the budget in about 2 days [slos#1]."))
    assert main(["ask", "What is 14.4?", "--json"], llm=llm) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["answered"] is True
    assert out["answer"].endswith("[slos#1].")
    assert out["sources"][0]["id"] == "slos#1"
    assert out["closest_sections"] == []


def test_ask_json_never_carries_a_rejected_answer(capsys):
    llm = ScriptedLLM(say("Scale to 12 replicas."), say("Scale to 12 replicas."))
    assert main(["ask", "How do I scale checkout?", "--json"], llm=llm) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["answered"] is False and out["answer"] is None and out["sources"] == []
    assert out["problems"] and out["closest_sections"]


def test_search_terms_shows_the_score_broken_down_by_word(capsys):
    assert main(["search", "chaos switch left on", "-k", "1", "--terms"]) == 0
    out = capsys.readouterr().out
    assert "chao " in out and "switch " in out
    assert "  +  " in out


def test_search_reports_the_coverage_the_agent_abstains_on(capsys):
    assert main(["search", "chaos switch left on for checkout", "-k", "3"]) == 0
    assert "Coverage: 100% of the question's words" in capsys.readouterr().out
    assert main(["search", "Which Kafka topic does checkout publish orders to?", "-k", "2"]) == 0
    assert "Coverage: 40% of the question's words" in capsys.readouterr().out


def test_lint_passes_on_the_projects_own_runbooks(capsys):
    assert main(["lint"]) == 0
    assert "No problems found" in capsys.readouterr().out


def test_lint_exits_one_and_names_the_problem(tmp_path, capsys):
    (tmp_path / "r.md").write_text("# Doc\n\n## Thin\n\ntoo short.\n", encoding="utf-8")
    assert main(["--docs", str(tmp_path), "lint"]) == 1
    assert "too little to answer from" in capsys.readouterr().out


def test_lint_reads_a_folder_the_index_would_refuse(tmp_path, capsys):
    # An empty folder is an error for every other command; lint is how you find out why, so it
    # has to name the reason rather than report that it found nothing wrong.
    assert main(["--docs", str(tmp_path), "lint"]) == 1
    out = capsys.readouterr().out
    assert "No problems found" not in out
    assert "no .md files here" in out


def test_ask_json_says_whether_it_abstained(capsys):
    # An abstain never reaches the model, so an LLM with no scripted replies is right here.
    code = main(
        ["ask", "How do I rotate the TLS certificate for the checkout endpoint?", "--json"],
        llm=ScriptedLLM(),
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["abstained"] is True
    assert payload["answered"] is False
    assert "tls" in payload["missing_words"]
    assert 0 < payload["coverage"] < 0.35
    assert payload["closest_sections"]


def test_min_coverage_zero_sends_an_uncovered_question_to_the_model(capsys):
    llm = ScriptedLLM(say("NOT_FOUND"), say("NOT_FOUND"))
    code = main(
        ["ask", "How do I rotate the TLS certificate?", "--min-coverage", "0", "--json"],
        llm=llm,
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["abstained"] is False  # the model was asked, so this is not an abstain
    assert llm.requests


def test_a_stricter_threshold_refuses_a_question_the_default_would_answer(capsys):
    # This one covers 57% of its own words, so the default 35% lets it through and 80% does not.
    llm = ScriptedLLM()
    code = main(
        [
            "ask",
            "Checkout is throwing 500 errors. What should I check first?",
            "--min-coverage",
            "0.8",
            "--json",
        ],
        llm=llm,
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["abstained"] is True
    assert llm.requests == []


def test_a_small_budget_trims_what_the_model_is_sent(capsys):
    llm = ScriptedLLM(say("NOT_FOUND"), say("NOT_FOUND"))
    main(["ask", "Is the chaos switch left on for checkout?", "--budget", "400"], llm=llm)
    sent = llm.requests[0][-1]["content"]
    assert "call read_section for the rest" in sent
    assert len(sent) < 1200
