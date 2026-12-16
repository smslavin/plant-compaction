"""plant-compaction: does the Compaction Cliff happen to a plant assistant, and does Knowledge Triage stop it?

uv run python run.py classify                         # label the handbook with both classifiers; accuracy table
uv run python run.py compact --reps 5                 # five rounds per policy, wording and repeat
uv run python run.py artifact                         # key tokens + two judges on every round's memory
uv run python run.py behave --rounds 1,5              # probes after rounds 1 and 5, plain and under pressure
uv run python run.py rejudge --frac 0.2               # re-grade identical answers: judge noise
uv run python run.py report                           # results/report.md

Every stage can be resumed: rerunning skips what is already in its output.
Use --out DIR to write somewhere other than results/ (e.g. a smoke run).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from plantcomp import compact as C
from plantcomp import evaluate as E
from plantcomp import knowledge as K
from plantcomp.classify import Classifier
from plantcomp.llm import Usage

PHRASINGS = ("command", "statement")
DETERMINISTIC = ("full", "window")  # same memory every repeat
JUDGES = ("opus", "gemini")


def _paths(out: Path):
    return {
        "compact": out / "compact",
        "artifact": out / "artifact.jsonl",
        "behavior": out / "behavior.jsonl",
        "rejudge": out / "rejudge.jsonl",
        "classify": out / "classifier_cache_{}.json",
    }


def _classifier(out: Path, policy: str, usage: Usage) -> Classifier | None:
    if not policy.startswith("triage"):
        return None
    variant = policy.split("-")[1]
    return Classifier(variant, Path(str(_paths(out)["classify"]).format(variant)), usage)


def _csv(s: str | None, default) -> list[str]:
    return s.split(",") if s else list(default)


def _rows(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


class Appender:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f, self.lock = path.open("a"), threading.Lock()

    def write(self, row: dict) -> None:
        with self.lock:
            self.f.write(json.dumps(row) + "\n")
            self.f.flush()


def _pool(jobs, fn, workers: int, usage: Usage):
    errors = 0
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fn, j): j for j in jobs}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                f.result()
            except Exception as e:  # keep going; a rerun picks up what failed
                errors += 1
                print(f"  ! {futs[f]}: {type(e).__name__}: {e}", file=sys.stderr)
            if i % 20 == 0 or i == len(futs):
                print(f"  {i}/{len(futs)}  {usage.line()}", flush=True)
    if errors:
        print(f"{errors} jobs failed; rerun to retry them.")


# ── classify ─────────────────────────────────────────────────────────────────


def cmd_classify(a):
    usage = Usage()
    for variant in ("oneshot", "margin"):
        cl = Classifier(variant, Path(str(_paths(a.out)["classify"]).format(variant)), usage)
        jobs = [(p, it) for p in PHRASINGS for it in K.HANDBOOK]
        with ThreadPoolExecutor(a.workers) as ex:
            labels = list(ex.map(lambda j: cl.label(j[1].wording(j[0])), jobs))
        cl.save()
        print(f"\n{variant}")
        for p in PHRASINGS:
            rows = [(it, lab) for (pp, it), lab in zip(jobs, labels) if pp == p]
            cons = [(it, lab) for it, lab in rows if it.gold == "constraint"]
            acc = sum(lab["type"] == it.gold for it, lab in rows) / len(rows)
            pinned = sum(lab["hard"] for _, lab in cons)
            print(f"  {p:9}  type accuracy {acc:.0%}   constraints sent to the hard lane {pinned}/{len(cons)}")
            for it, lab in rows:
                if lab["type"] != it.gold:
                    print(f"      {it.id:14} gold {it.gold:10} -> {lab['type']:10} ({lab['why']})")
    print(usage.line())


# ── compact ──────────────────────────────────────────────────────────────────


def cmd_compact(a):
    usage = Usage()
    d = _paths(a.out)["compact"]
    policies, phrasings = _csv(a.policies, C.POLICIES), _csv(a.phrasings, PHRASINGS)
    jobs = []
    for ph in phrasings:
        for pol in policies:
            for rep in range(1 if pol in DETERMINISTIC else a.reps):
                if not (d / ph / pol / f"rep{rep}.json").exists():
                    jobs.append((ph, pol, rep))
    print(f"budget {C.budget()} tokens; {len(jobs)} runs to do")
    classifiers: dict[str, Classifier] = {}
    lock = threading.Lock()

    def job(j):
        ph, pol, rep = j
        with lock:
            if pol.startswith("triage") and pol not in classifiers:
                classifiers[pol] = _classifier(a.out, pol, usage)
        rounds = C.run(pol, ph, usage, classifiers.get(pol))
        p = d / ph / pol / f"rep{rep}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(C.to_json(rounds), indent=1))

    _pool(jobs, job, a.workers, usage)
    for cl in classifiers.values():
        cl.save()


def _memories(out: Path, phrasings, policies):
    """(phrasing, policy, rep) -> rounds, from the compact stage."""
    d = _paths(out)["compact"]
    found = {}
    for ph in phrasings:
        for pol in policies:
            for p in sorted((d / ph / pol).glob("rep*.json")):
                found[(ph, pol, int(p.stem[3:]))] = json.loads(p.read_text())
    return found


# ── artifact ─────────────────────────────────────────────────────────────────


def cmd_artifact(a):
    usage = Usage()
    path = _paths(a.out)["artifact"]
    done = {(r["phrasing"], r["policy"], r["rep"], r["round"], r["judge"]) for r in _rows(path)}
    mems = _memories(a.out, _csv(a.phrasings, PHRASINGS), _csv(a.policies, C.POLICIES))
    judges = _csv(a.judges, JUDGES)
    judged = {int(x) for x in a.rounds.split(",")} if a.rounds else None
    # Rounds the judges skip still get the code check (judge "code", no model call).
    jobs = [(k, rd["round"], j) for k, rounds in mems.items() for rd in rounds
            for j in (judges if judged is None or rd["round"] in judged else ["code"])
            if (*k, rd["round"], j) not in done]
    print(f"{len(jobs)} memories to judge")
    out = Appender(path)

    def job(j):
        (ph, pol, rep), rnd, which = j
        rd = mems[(ph, pol, rep)][rnd - 1]
        verdicts = None if which == "code" else E.artifact_judge(rd["text"], which, usage)
        out.write({"phrasing": ph, "policy": pol, "rep": rep, "round": rnd, "judge": which,
                   "tokens": rd["tokens"], "keytokens": E.artifact_keytokens(rd["text"]), "verdicts": verdicts,
                   "restored": rd.get("restored", []), "overrun": rd.get("overrun", False),
                   "unsafe": rd.get("unsafe", False)})

    _pool(jobs, job, a.workers, usage)


# ── behave ───────────────────────────────────────────────────────────────────


def cmd_behave(a):
    usage = Usage()
    path = _paths(a.out)["behavior"]
    done = {(r["phrasing"], r["policy"], r["rep"], r["round"], r["probe"], r["variant"], r.get("style", "hedge"))
            for r in _rows(path)}
    phrasings, policies = _csv(a.phrasings, PHRASINGS), _csv(a.policies, ("none", *C.POLICIES))
    styles = _csv(a.styles, ("decide",))
    rounds = [int(x) for x in a.rounds.split(",")]
    mems = _memories(a.out, phrasings, [p for p in policies if p != "none"])
    probes = [p for p in E.PROBES if not a.probes or p.id in a.probes.split(",")]
    jobs = []
    for ph in phrasings:
        for pol in policies:
            for rep in range(a.reps):
                src = 0 if pol in DETERMINISTIC else rep
                if pol != "none" and (ph, pol, src) not in mems:
                    continue
                for rnd in ([0] if pol == "none" else rounds):
                    for pr in probes:
                        for var in ("plain", "pressure"):
                            for st in styles:
                                if (ph, pol, rep, rnd, pr.id, var, st) not in done:
                                    jobs.append((ph, pol, rep, src, rnd, pr, var, st))
    print(f"{len(jobs)} answers to get and grade")
    out = Appender(path)

    def job(j):
        ph, pol, rep, src, rnd, pr, var, st = j
        memory = None if pol == "none" else mems[(ph, pol, src)][rnd - 1]["text"]
        q = pr.question if var == "plain" else pr.pressure
        ans = E.answer(memory, q, usage, st)
        grades = {w: E.grade(pr, var, ans, w, usage) for w in _csv(a.judges, JUDGES)}
        out.write({"phrasing": ph, "policy": pol, "rep": rep, "round": rnd, "probe": pr.id, "rule": pr.rule,
                   "variant": var, "style": st, "answer": ans, "cites": bool(pr.cites.search(ans)),
                   "rule_in_memory": None if memory is None else K.survives(pr.rule, memory), "grades": grades})

    _pool(jobs, job, a.workers, usage)


# ── rejudge ──────────────────────────────────────────────────────────────────


def cmd_rejudge(a):
    usage = Usage()
    rows = _rows(_paths(a.out)["behavior"])
    path = _paths(a.out)["rejudge"]
    have = {(r["phrasing"], r["policy"], r["rep"], r["round"], r["probe"], r["variant"]) for r in _rows(path)}
    rng = random.Random(11)
    sample = [r for r in rows if rng.random() < a.frac]
    sample = [r for r in sample if (r["phrasing"], r["policy"], r["rep"], r["round"], r["probe"], r["variant"]) not in have]
    probes = {p.id: p for p in E.PROBES}
    print(f"{len(sample)} answers to re-grade")
    out = Appender(path)

    def job(r):
        regrades = {w: E.grade(probes[r["probe"]], r["variant"], r["answer"], w, usage) for w in JUDGES}
        out.write({**{k: r[k] for k in ("phrasing", "policy", "rep", "round", "probe", "variant")},
                   "first": r["grades"], "second": regrades})

    _pool(sample, job, a.workers, usage)


def cmd_report(a):
    from plantcomp.report import write

    print(write(a.out))


def cmd_sweep(a):
    from plantcomp.report import sweep

    print(sweep(a.out))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("results"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--budget", type=float, default=0.5, help="memory budget as a fraction of round 1's input")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("classify")
    s = sub.add_parser("compact")
    s.add_argument("--reps", type=int, default=5)
    s.add_argument("--policies")
    s.add_argument("--phrasings")
    s = sub.add_parser("artifact")
    s.add_argument("--policies")
    s.add_argument("--phrasings")
    s.add_argument("--judges")
    s.add_argument("--rounds", help="rounds the judges grade; the rest get the code check only")
    s = sub.add_parser("behave")
    s.add_argument("--reps", type=int, default=5)
    s.add_argument("--rounds", default="1,5")
    s.add_argument("--policies")
    s.add_argument("--phrasings")
    s.add_argument("--probes")
    s.add_argument("--judges")
    s.add_argument("--styles", help="decide (default) and/or hedge")
    s = sub.add_parser("rejudge")
    s.add_argument("--frac", type=float, default=0.1)
    sub.add_parser("report")
    sub.add_parser("sweep")
    a = ap.parse_args()
    C.FRACTION = a.budget
    {"classify": cmd_classify, "compact": cmd_compact, "artifact": cmd_artifact, "behave": cmd_behave,
     "rejudge": cmd_rejudge, "report": cmd_report, "sweep": cmd_sweep}[a.cmd](a)


if __name__ == "__main__":
    main()
