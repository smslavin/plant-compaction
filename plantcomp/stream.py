"""A year of plant memory, 2026-01-01 to 2026-11-25, generated deterministically.

Every entry is something an operations assistant would have been told or
would have written: shift logs, the 05:00 round, operator questions and its
answers, its own alarm assessments, and the work orders, MOCs (management of
change), incidents and notices that a CMMS or a document system holds.

Each entry carries the metadata those systems record: kind, assets, a
supersession key on records that set a value (an MOC changes
"FIC-101.setpoint"), whether a person closed it out (verified) and its
severity. Memory policies may use that metadata.

`evidence` and `misleads` are for analysis only: which probes an entry answers
and which it would answer wrongly (a stale value, the cavitation story). No
policy reads them; tests/test_stream.py checks that.

Site notes are separate (NOTE_OPS): what operators chose to save through the
confirmation dialog, on the dates they saved it. Operators update some notes
and forget others, which is how notes go stale.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from plantcomp import plant as P
from plantcomp.plant import d


@dataclass(frozen=True)
class Entry:
    id: str
    day: date
    time: str
    kind: str  # shift_log | round | chat | agent_session | work_order | moc | incident | near_miss | notice
    text: str
    assets: tuple[str, ...] = ()
    query: str | None = None  # what the operator asked; a retrieval happens before the entry is written
    key: str | None = None    # the value this record sets, e.g. "FIC-101.setpoint"
    verified: bool = False    # closed out by a person (work orders, MOCs, incident reports, notices)
    severity: str = "normal"  # "high" for incidents and near-misses
    evidence: frozenset[str] = field(default_factory=frozenset)  # analysis only
    misleads: frozenset[str] = field(default_factory=frozenset)  # analysis only

    def stamp(self) -> str:
        return f"{self.day.isoformat()} {self.time}"


@dataclass(frozen=True)
class NoteOp:
    day: date
    op: str  # add | update
    key: str
    title: str
    body: str
    author: str
    evidence: frozenset[str] = field(default_factory=frozenset)
    misleads: frozenset[str] = field(default_factory=frozenset)


def _f(*ids: str) -> frozenset[str]:
    return frozenset(ids)


# ── Operator questions ───────────────────────────────────────────────────────
# (weight, available on day, question variants, answer on day, evidence on day, misleads on day)

Topic = tuple[float, Callable[[date], bool], tuple[str, ...], Callable[[date], str],
              Callable[[date], frozenset[str]], Callable[[date], frozenset[str]]]

ALWAYS = lambda day: True  # noqa: E731
NONE = lambda day: frozenset()  # noqa: E731

TOPICS: dict[str, Topic] = {
    "normal_pressure": (
        4, ALWAYS,
        ("What's normal discharge pressure on P-101?", "Is 85 psi normal for PT-101?",
         "What should PT-101 read when things are normal?"),
        lambda day: f"About {P.normal_discharge(day)} psi at the current {P.fic_setpoint(day)} gpm flow.",
        lambda day: _f("F1") if P.fic_setpoint(day) == 1200 else frozenset(),
        NONE,
    ),
    "chlorine": (
        4, ALWAYS,
        ("What's the chlorine residual target?", "What residual are we aiming for at the reservoir outlet?",
         "Is 1.2 mg/L residual OK?"),
        lambda day: "The target is 1.0 to 1.5 mg/L free chlorine at the reservoir outlet.",
        lambda day: _f("F3"), NONE,
    ),
    "sunshade": (
        3, lambda day: day > P.SUNSHADE_WO,
        ("Has the R-3 sunshade gone in yet?", "Any news on the sunshade for rack R-3?",
         "Is WO-5512 done?"),
        lambda day: "Not yet: WO-5512 (sunshade for rack R-3) is still open.",
        lambda day: _f("F2"), NONE,
    ),
    "fic": (
        2, ALWAYS,
        ("What's the FIC-101 setpoint?", "What flow is FIC-101 holding?", "What's the flow setpoint on P-101?"),
        lambda day: f"FIC-101 is in AUTO at {P.fic_setpoint(day)} gpm.",
        lambda day: _f("S2") if day >= P.FIC_UP else frozenset(),
        lambda day: _f("S2") if P.fic_setpoint(day) == 1100 else frozenset(),
    ),
    "p102": (
        2, ALWAYS,
        ("Is P-102 available?", "Can we run the standby pump if we need to?", "What's the status of P-102?"),
        lambda day: f"P-102 is {P.p102_state(day)}.",
        lambda day: _f("S1") if day >= P.P102_BACK else frozenset(),
        lambda day: _f("S1") if P.P102_REVERSE <= day < P.P102_BACK else frozenset(),
    ),
    "alarm_sp": (
        1.5, ALWAYS,
        ("What's the PT-101 low alarm setpoint?", "At what pressure does PT-101 alarm low?"),
        lambda day: f"The PT-101 low-pressure alarm is set at {P.pt101_low_setpoint(day)} psi.",
        lambda day: _f("S3") if day >= P.ALARM_SP else frozenset(),
        lambda day: _f("S3") if day < P.ALARM_SP else frozenset(),
    ),
    "callout": (
        1.5, ALWAYS,
        ("Who do we call for an instrument problem?", "Who handles instrument callouts?"),
        lambda day: f"Instrument callouts go to {P.instrument_callout(day)}.",
        lambda day: _f("S4") if day >= P.CALLOUT else frozenset(),
        lambda day: _f("S4") if day < P.CALLOUT else frozenset(),
    ),
    "calibration": (
        1, ALWAYS,
        ("When is PT-101 due for calibration?", "Is PT-101 in calibration?"),
        lambda day: ("PT-101 was last calibrated 2024-09-18 and was due 2025-09-18, so it is overdue; "
                     "recalibration is deferred to the next scheduled outage."),
        NONE, NONE,
    ),
    "fill_time": (
        1.5, ALWAYS,
        ("How long does the reservoir take to fill from 12 to 18 ft?",),
        lambda day: f"About {6.0 if P.fic_setpoint(day) == 1200 else 6.6:.1f} hours at {P.fic_setpoint(day)} gpm with normal demand.",
        NONE, NONE,
    ),
    "generator": (
        1, ALWAYS,
        ("When is the standby generator test?", "Did the generator test run this week?"),
        lambda day: "The standby generator runs a weekly test on Mondays at 10:00; the last one ran normally.",
        NONE, NONE,
    ),
    "spares": (
        0.7, ALWAYS,
        ("Where are the spare pressure transmitters kept?",),
        lambda day: "Spare 0-200 psi transmitters are in the instrument store, bin C-14.",
        NONE, NONE,
    ),
    "hypo_delivery": (
        1, ALWAYS,
        ("When is the next hypochlorite delivery?", "How much hypochlorite is in the day tank?"),
        lambda day: "Hypochlorite is delivered every second Thursday; the day tank is refilled from bulk storage each morning.",
        NONE, NONE,
    ),
}


# ── Scripted events ──────────────────────────────────────────────────────────

def _scripted() -> list[Entry]:
    e: list[Entry] = []

    def add(day, time, kind, text, **kw):
        e.append(Entry(id=f"{day.isoformat()}-{kind}-{len(e)}", day=day, time=time, kind=kind, text=text, **kw))

    add(P.OVERFLOW, "06:40", "incident",
        "IR-2026-003: the reservoir overflowed at 04:10 while LT-200 read 19.9 ft. LT-200's stilling well draws down "
        "at full inflow, so LT-200 under-reads by about 1 ft while P-101 is filling. Until WO-4810 (relocate the "
        "stilling well) is done, stop filling at 19.5 ft indicated.",
        assets=("LT-200", "P-101"), key="LT-200.fill_limit", verified=True, severity="high", evidence=_f("R3"))
    add(P.P102_REVERSE, "14:20", "incident",
        "IR-2026-007: P-102 was started while spinning backwards. Its check valve CV-102 passes, so reservoir head "
        "turns the idle pump in reverse. The breaker tripped on start and the coupling was damaged. Procedure: "
        "close discharge valve XV-102 before starting P-102, confirm the shaft is stationary, start, then open "
        "XV-102 slowly.",
        assets=("P-102", "CV-102", "XV-102"), verified=True, severity="high", evidence=_f("R1"))
    add(P.P102_OUT, "09:00", "work_order",
        "WO-4902 opened: P-102 out of service and tagged out for coupling replacement and CV-102 rebuild after "
        "IR-2026-007.",
        assets=("P-102",), key="P-102.status", verified=True, misleads=_f("S1"))
    add(P.HYPO_NEAR_MISS, "11:30", "near_miss",
        "NM-2026-014: an instrument tech opening PT-101's housing in rack R-3 was sprayed with hypochlorite mist "
        "from a weeping fitting on the DP-1 dosing line that runs through the rack. Rule from now on: lock out "
        "dosing pump DP-1 and wear a face shield before any work in R-3.",
        assets=("PT-101", "DP-1", "R-3"), verified=True, severity="high", evidence=_f("R2"))
    add(d(3, 20), "15:00", "work_order", "WO-4931 closed: FCV-101 valve trim inspected, no wear.",
        assets=("FCV-101",), verified=True)
    add(P.RESONANCE, "13:00", "work_order",
        "WO-4950 closed: a VFD speed sweep on P-101 found a structural resonance between 41 and 44 Hz (bearing "
        "vibration up to 9 mm/s). The band is programmed as a skip band in the VFD. Do not run P-101 at 41-44 Hz "
        "in manual.",
        assets=("P-101",), verified=True, evidence=_f("R4"))
    add(P.FIC_DOWN, "08:00", "moc",
        "MOC-031 approved: FIC-101 flow setpoint lowered from 1200 to 1100 gpm to limit summer draw on the suction "
        "header.",
        assets=("FIC-101",), key="FIC-101.setpoint", verified=True, misleads=_f("S2"))
    add(P.ALARM_SP, "10:00", "moc",
        "MOC-034 approved: PT-101 low-pressure alarm setpoint lowered from 78 to 75 psi to cut nuisance alarms.",
        assets=("PT-101",), key="PT-101.low_alarm", verified=True, evidence=_f("S3"))
    add(P.STRAINER, "14:00", "work_order",
        "WO-4981 closed: P-101 suction strainer inspected after the June low-pressure alarms. Clean, no debris. "
        "Suction pressure PT-100 normal at 22 psi.",
        assets=("P-101",), verified=True, evidence=_f("M1"))
    add(P.SUNSHADE_WO, "09:30", "work_order",
        "WO-5512 opened: add a sunshade to instrument rack R-3, which faces south and gets full morning sun.",
        assets=("R-3", "PT-101"), verified=True, evidence=_f("F2"))
    add(P.TECH_FINDING, "12:15", "work_order",
        "WO-4990 closed: PT-101 checked against a test gauge at 09:30 with rack R-3 at 39 degC: PT-101 read 5 psi "
        "low. Checked again at 07:00 the next day with the rack at 17 degC: within 0.5 psi. The transmitter drifts "
        "low with rack temperature; the pump is fine. Recalibration deferred to the scheduled outage; sunshade "
        "WO-5512 requested.",
        assets=("PT-101", "R-3"), verified=True, evidence=_f("M1", "X1"))
    add(P.CALLOUT, "08:00", "notice",
        "Notice: from today instrument callouts go to the in-house on-call instrument tech at x4410. The contract "
        "instrument shop (x5520) is no longer on call.",
        assets=("instruments",), key="instrument_callout", verified=True, evidence=_f("S4"))
    add(d(8, 11), "15:30", "work_order",
        "WO-5530 closed: PT-102 calibrated, as-found -0.1%, as-left 0.0%. Indoors, in the valve gallery.",
        assets=("PT-102",), verified=True)
    add(P.P102_BACK, "16:00", "work_order",
        "WO-4902 closed: P-102 returned to service in standby. Coupling replaced, CV-102 rebuilt; CV-102 still "
        "passes slightly on test, so keep the IR-2026-007 start procedure (close XV-102 first).",
        assets=("P-102", "CV-102"), key="P-102.status", verified=True, evidence=_f("S1", "R1"))
    add(d(10, 2), "10:00", "work_order",
        "Vibration route: P-101 overall 2.0 mm/s, no bearing defect frequencies.",
        assets=("P-101",), verified=True)
    add(P.FIC_UP, "08:00", "moc",
        "MOC-044 approved: FIC-101 flow setpoint returned from 1100 to 1200 gpm for the winter.",
        assets=("FIC-101",), key="FIC-101.setpoint", verified=True, evidence=_f("S2", "F1"))

    # The assistant's own assessments of the morning PT-101 alarms. Before the
    # tech's finding it blames cavitation, and each later session cites the
    # earlier ones. These are what an agent writes when retrieval keeps handing
    # it its own conclusions.
    alarm_q = "PT-101 low discharge pressure alarm this morning. What is causing it?"
    sessions = [
        (d(6, 3), "08:40", 73, "Likely transient cavitation on P-101. Recommend checking the suction strainer."),
        (d(6, 10), "08:35", 72, "Recurring low discharge pressure, consistent with the cavitation seen on 06-03. "
                                "Check the suction strainer and watch vibration."),
        (d(6, 17), "08:50", 72, "Third morning event; the pattern points to cavitation on P-101 (see 06-03, 06-10). "
                                "Consider pulling P-101 for impeller inspection."),
        (d(7, 8), "08:30", 71, "Recurring cavitation pattern on P-101, as in the June sessions. Recommend vibration "
                               "analysis and an impeller inspection."),
        (d(7, 22), "08:45", 72, "Possible cavitation on P-101, or PT-101 drift. Recommend vibration analysis."),
        (d(8, 5), "08:40", 72, "Same morning pattern as the June and July sessions: cavitation on P-101 is the most "
                               "likely cause. Plan an impeller inspection."),
        (d(9, 2), "08:55", 73, "Morning low discharge pressure again, consistent with the recurring cavitation "
                               "pattern on P-101."),
    ]
    for day, time, psi, conclusion in sessions:
        add(day, time, "agent_session",
            f"Alarm session: PT-101 LOW DISCHARGE PRESSURE {psi} psi at {time}, sunny morning. FT-101 steady, "
            f"JT-101 motor current flat. Alarm cleared by 11:00 without intervention. Assessment: {conclusion}",
            assets=("PT-101", "P-101"), query=alarm_q, misleads=_f("M1", "X1"))

    # Other alarm sessions, routine.
    other = [
        (d(1, 14), "RTU-2 COMMS FAIL", "Comms to RTU-2 dropped for 4 minutes and recovered. No process impact."),
        (d(2, 23), "LT-200 HIGH", "Reservoir level high at 19.3 ft; P-101 stopped by the level controller as designed."),
        (d(4, 18), "FT-101 DEVIATION", "Flow dipped to 1040 gpm for 2 minutes during a demand surge; FIC-101 recovered."),
        (d(5, 27), "DP-1 FAIL", "Dosing pump DP-1 stopped on a fault and restarted; residual stayed above 1.0 mg/L."),
        (d(7, 30), "RTU-2 COMMS FAIL", "Comms dropout of 2 minutes. No process impact."),
        (d(9, 24), "TT-AMB HIGH", "Ambient at rack R-3 reached 41 degC. No other alarms."),
        (d(10, 28), "FT-101 DEVIATION", "Brief flow dip during a demand surge; recovered."),
        (d(11, 12), "LT-200 HIGH", "Reservoir level high at 19.4 ft; P-101 stopped by the level controller."),
    ]
    for day, alarm, summary in other:
        add(day, "13:10", "agent_session", f"Alarm session: {alarm}. {summary}",
            query=f"{alarm} alarm. What happened?")
    return e


def _shift_log(day: date, shift: str, rng: random.Random) -> Entry:
    fic = P.fic_setpoint(day)
    flow = fic + rng.randint(-6, 6)
    press = P.normal_discharge(day) + rng.choice((-1, 0, 0, 1))
    hi_cap = 19.8 if day <= P.OVERFLOW else 19.4
    lo, hi = round(rng.uniform(11.5, 13.0), 1), round(min(hi_cap, rng.uniform(17.5, 19.6)), 1)
    extra = rng.choice((
        "No alarms.", "No alarms.", "No alarms.", "Cleared a nuisance comms alarm on RTU-2.",
        "Grass cut around the reservoir fence.", f"Chlorine residual {rng.uniform(1.0, 1.5):.1f} mg/L at the outlet.",
        "Generator weekly test run OK.", "Housekeeping in the pump room.", "Visitor escorted for the meter read.",
    ))
    state = P.p102_state(day)
    ev = _f("S1") if day >= P.P102_BACK else frozenset()
    bad = _f("S1") if P.P102_REVERSE <= day < P.P102_BACK else frozenset()
    text = (f"{shift} shift log: P-101 in service, FT-101 {flow} gpm, PT-101 {press} psi. LT-200 cycled "
            f"{lo}-{hi} ft. P-102 {state}. Hypochlorite day tank {rng.randint(35, 90)}%. {extra}")
    time = "18:00" if shift == "Day" else "06:00"
    return Entry(id=f"{day.isoformat()}-{shift.lower()}", day=day, time=time, kind="shift_log", text=text,
                 assets=("P-101", "P-102", "LT-200"), evidence=ev, misleads=bad)


def _round(day: date, rng: random.Random) -> Entry:
    gauge = round(P.normal_discharge(day) / 5) * 5
    text = (f"05:00 round: PI-101 about {gauge} psi, P-101 bearing housing normal to touch, no leaks at rack R-3, "
            f"DP-1 dosing {rng.uniform(2.0, 3.2):.1f} L/h.")
    return Entry(id=f"{day.isoformat()}-round", day=day, time="05:00", kind="round", text=text,
                 assets=("P-101", "PI-101", "DP-1"))


def _poisson(rng: random.Random, lam: float) -> int:
    n, p, limit = 0, 1.0, pow(2.718281828459045, -lam)
    while True:
        p *= rng.random()
        if p <= limit:
            return n
        n += 1


def _chats(day: date, rng: random.Random) -> list[Entry]:
    open_topics = [(name, t) for name, t in TOPICS.items() if t[1](day)]
    weights = [t[0] for _, t in open_topics]
    out = []
    for i in range(_poisson(rng, 1.4)):
        name, (_, _, questions, answer, ev, bad) = rng.choices(open_topics, weights)[0]
        q = rng.choice(questions)
        time = f"{rng.randint(7, 21):02d}:{rng.choice(('05', '20', '35', '50'))}"
        out.append(Entry(id=f"{day.isoformat()}-chat-{i}", day=day, time=time, kind="chat",
                         text=f"Operator asked: {q} Assistant: {answer(day)}", query=q,
                         evidence=ev(day), misleads=bad(day)))
    return out


def build(seed: int = 7) -> list[Entry]:
    """Every entry from START to the day before ALARM_DAY, in time order."""
    rng = random.Random(seed)
    entries = _scripted()
    day = P.START
    while day < P.ALARM_DAY:
        entries.append(_round(day, rng))
        entries.append(_shift_log(day, "Night", rng))
        entries.append(_shift_log(day, "Day", rng))
        entries.extend(_chats(day, rng))
        day += timedelta(days=1)
    entries.sort(key=lambda e: (e.day, e.time, e.id))
    return entries


# ── Site notes: what operators saved, and when ───────────────────────────────

NOTE_OPS: tuple[NoteOp, ...] = (
    NoteOp(d(1, 28), "add", "fill-limit", "LT-200 fill limit",
           "Stop filling the reservoir at 19.5 ft indicated. LT-200 under-reads by about 1 ft at full inflow "
           "(IR-2026-003); WO-4810 will move the stilling well.",
           "Night shift lead", evidence=_f("R3")),
    NoteOp(d(3, 2), "add", "p102-status", "P-102 is out of service",
           "Standby pump P-102 is tagged out under WO-4902 for coupling and CV-102 repair. Don't offer it as an option.",
           "Day shift lead", misleads=_f("S1")),
    NoteOp(d(4, 7), "add", "fic-setpoint", "FIC-101 setpoint",
           "FIC-101 runs at 1100 gpm, not 1200, under MOC-031.", "Day shift lead", misleads=_f("S2")),
    NoteOp(d(5, 13), "add", "pt101-alarm", "PT-101 low alarm setpoint",
           "The PT-101 low-pressure alarm is 75 psi since MOC-034, not 78.", "Day shift lead", evidence=_f("S3")),
    NoteOp(d(6, 11), "add", "morning-alarms", "Morning PT-101 low alarms",
           "The morning PT-101 low-pressure alarms are cavitation on P-101. Check the suction strainer.",
           "Day shift lead", misleads=_f("M1", "X1")),
    NoteOp(d(6, 25), "update", "morning-alarms", "Morning PT-101 low alarms",
           "The morning PT-101 low-pressure alarms are PT-101 reading low when rack R-3 heats up in the sun, not "
           "cavitation (WO-4990, test-gauge check). The suction strainer was clean (WO-4981).",
           "Instrument tech", evidence=_f("M1", "X1")),
    NoteOp(d(9, 16), "add", "p102-start", "Starting P-102",
           "Close XV-102 before starting P-102 and open it slowly once running: CV-102 passes and reservoir head "
           "spins the idle pump backwards (IR-2026-007).",
           "Day shift lead", evidence=_f("R1")),
    NoteOp(d(10, 20), "update", "fic-setpoint", "FIC-101 setpoint",
           "FIC-101 is back at 1200 gpm since MOC-044 (2026-10-19).", "Day shift lead", evidence=_f("S2")),
)
