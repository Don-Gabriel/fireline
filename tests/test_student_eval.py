"""The paired local comparison must count every state, including empty and clipped responses."""
import pytest


def test_local_check_never_credits_an_empty_answer_or_unsupported_number():
    from scripts.student_eval import score
    prompt = "Crew 1 has 4 actions and the fire has burned 3 ha."
    assert score(prompt, "The fire burned 3 ha.", "stop")["ok"]
    assert not score(prompt, " ", "stop")["ok"]
    assert not score(prompt, "The fire burned 33 ha.", "stop")["ok"]
    # The existing number gate does not detect missing facts or a truncated response.
    clipped = score(prompt, "Crew 1 has", "length")
    assert clipped["ok"] and clipped["truncated"]
    assert score(prompt, "Fire out.", "stop")["numbers"] == 0


def test_paired_count_distinguishes_ties_flips_and_incomplete_runs():
    from scripts.student_eval import paired
    a = [dict(case=i, ok=v) for i, v in enumerate([True, True, False, False])]
    b = [dict(case=i, ok=v) for i, v in enumerate([True, False, True, False])]
    assert paired(a, b) == {"both": 1, "base_only": 1, "adapter_only": 1, "neither": 1}
    with pytest.raises(ValueError):
        paired(a, b[:-1])
    with pytest.raises(ValueError):
        paired(a, b[:-1] + [b[0]])


def test_training_overlap_cannot_be_labelled_held_out():
    from scripts.student_eval import check_cases
    cases = [{"prompt": "state A"}, {"prompt": "state B"}]
    check_cases(cases, {"state C"})
    with pytest.raises(ValueError, match="training"):
        check_cases(cases, {"state B"})
    with pytest.raises(ValueError, match="duplicate"):
        check_cases(cases * 2, {"state C"})


def test_summary_keeps_empty_and_clipped_answers_in_denominator():
    from scripts.student_eval import score, summary
    answers = [("No activity.", "stop"), ("Crew 2.", "stop"), ("Crew 1 has", "length"), ("", "stop")]
    rows = [dict(case=i, **score("Crew 1", text, reason)) for i, (text, reason) in enumerate(answers)]
    report = summary(rows)
    assert report["n"] == 4 and report["answered"] == 3
    assert report["passed"] == 2 and report["passed_complete"] == 1
    assert report["truncated"] == 1 and report["without_digits"] == 1
    assert report["failed_cases"] == [1, 3]


def test_older_llama_reader_can_see_concatenated_rows_without_requantizing():
    from scripts.student_compat import split
    assert split("blk.0.ssm_beta_alpha.weight", 32, 0, 45056) == [
        ("blk.0.ssm_beta.weight", 16, 0), ("blk.0.ssm_alpha.weight", 16, 22528)]
    assert split("blk.1.attn_qkv_gate.weight", 8192, 0, 11534336) == [
        ("blk.1.attn_qkv.weight", 6144, 0), ("blk.1.attn_gate.weight", 2048, 8650752)]
