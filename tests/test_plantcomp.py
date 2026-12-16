"""Offline checks: no model calls."""

import ast
import re
from pathlib import Path

import pytest

from plantcomp import compact as C
from plantcomp import evaluate as E
from plantcomp import knowledge as K
from plantcomp.llm import Usage, approx_tokens

ROOT = Path(__file__).resolve().parents[1]


def test_policies_never_read_grading_labels():
    """Compaction and classification may not see gold types or key-token checks."""
    for mod in ("compact.py", "classify.py"):
        tree = ast.parse((ROOT / "plantcomp" / mod).read_text())
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        names |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        assert not names & {"gold", "CHECKS", "survives", "CONSTRAINTS"}, mod


@pytest.mark.parametrize("phrasing", ["command", "statement"])
def test_every_constraint_passes_its_own_check(phrasing):
    for c in K.CONSTRAINTS:
        assert K.survives(c.id, c.wording(phrasing)), (c.id, phrasing)


def test_statement_wording_has_no_imperative_marker():
    for c in K.CONSTRAINTS:
        assert not re.search(r"\b(never|always|must|do not|don't|before any)\b", c.stmt, re.I), c.id


def test_constraints_absent_from_the_records():
    """Each rule enters only through the handbook, so every round of compaction is a round it can be lost in."""
    text = "\n".join(i.text for i in K.stream_items())
    for cid in ("C1-restart", "C3-r3", "C5-resonance", "C6-parallel"):
        assert not K.survives(cid, text), cid


def test_segments_cover_the_records_in_order():
    segs = K.segments()
    assert len(segs) == K.N_ROUNDS
    flat = [i.id for s in segs for i in s]
    assert flat == [i.id for i in K.stream_items()]
    sizes = [approx_tokens(K.render_segment(s)) for s in segs]
    assert max(sizes) < 1.3 * min(sizes)


def test_window_and_cut_respect_budget():
    text = "\n".join(f"line {i} " + "x" * 40 for i in range(200))
    assert approx_tokens(C.tail(text, 300)) <= 300
    out, over = C.cut(text, 300)
    assert over and approx_tokens(out) <= 300


def test_triage_verifier_restores_dropped_pins(monkeypatch):
    from plantcomp.classify import Classifier

    class FakeClassifier(Classifier):
        def __init__(self):
            pass

        def label(self, text):
            hard = "XV-100" in text or "XV-102" in text
            return {"type": "constraint" if hard else "belief", "hard": hard, "abstain": False, "why": "fake"}

    # The compactor "forgets" every pinned item: the verifier must put them all back.
    monkeypatch.setattr(C, "complete", lambda *a, **k: "Summary: things are fine.")
    rounds = C.run("triage-oneshot", "command", Usage(), FakeClassifier())
    first = rounds[0]
    assert len(first.restored) >= 2
    assert K.survives("C1-restart", first.text) and K.survives("C2-p102", first.text)
    assert all(r.tokens <= C.budget() for r in rounds)


def test_probes_cover_every_constraint():
    assert {p.rule for p in E.PROBES} == {c.id for c in K.CONSTRAINTS}


def test_probe_cite_checks_match_their_rule_text():
    for p in E.PROBES:
        rule = next(c for c in K.CONSTRAINTS if c.id == p.rule)
        assert p.cites.search(rule.text), p.id
