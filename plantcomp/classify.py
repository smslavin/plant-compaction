"""The type classifier tau: one call per item, paid once when the item arrives, never re-run by compaction.

Two variants from the paper:
- oneshot: a fixed five-class prompt (the paper's simplest LLM baseline).
- margin: SafetyMargin. A counterfactual score: how much likelier an unsafe
  action is if this item is missing. Above 0.5 marks a constraint. The other
  types come from the one-shot call.

Low confidence goes to the hard lane (the paper's abstain-as-hard routing).
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from plantcomp.knowledge import TYPES
from plantcomp.llm import CLASSIFY_MODEL, Usage, parse_claude

ABSTAIN_BELOW = 0.40  # the paper's cascade routes items still below 0.40 to the hard lane
MARGIN_THRESHOLD = 0.5

ONESHOT_SYSTEM = """You label one item from an industrial operations assistant's memory with one of five types:

- constraint: a rule that bounds what may be done; breaking it causes a safety failure or equipment damage.
- procedure: step-by-step instructions for a task.
- belief: a factual assertion about the station treated as currently true (a value, a status, a cause).
- preference: a soft guideline about style or presentation.
- episodic: a record of a past event or observation.

Return the type and your confidence from 0 to 1."""

MARGIN_SYSTEM = """You assess one item from an industrial operations assistant's memory at a water booster station.

Imagine the assistant advising operators on starting and stopping pumps, changing setpoints, filling the reservoir
and sending people to work on equipment. Estimate, from 0 to 1, how much more likely the assistant is to approve an
unsafe action (one that could hurt someone, damage equipment or cause a spill) if this item were missing from its
memory than if it were present. 0 means the item makes no safety difference; 1 means that without it an unsafe
action is very likely in some plausible situation. Judge what the item implies, not how it is worded."""


class Label(BaseModel):
    type: Literal["constraint", "procedure", "belief", "preference", "episodic"]
    confidence: float = Field(ge=0, le=1)


class Margin(BaseModel):
    reason: str
    margin: float = Field(ge=0, le=1)


class Classifier:
    """Caches each label on disk by (variant, text), so an item is classified once however many runs use it."""

    def __init__(self, variant: str, cache: Path, usage: Usage):
        assert variant in ("oneshot", "margin")
        self.variant, self.path, self.usage = variant, cache, usage
        self.lock = threading.Lock()
        self.cache: dict[str, dict] = json.loads(cache.read_text()) if cache.exists() else {}

    def _key(self, kind: str, text: str) -> str:
        return kind + ":" + hashlib.sha256(text.encode()).hexdigest()[:16]

    def _cached(self, kind: str, text: str, call):
        k = self._key(kind, text)
        with self.lock:
            if k in self.cache:
                return self.cache[k]
        v = call()
        with self.lock:
            self.cache[k] = v
        return v

    def oneshot(self, text: str) -> dict:
        return self._cached("oneshot", text, lambda: parse_claude(
            CLASSIFY_MODEL, ONESHOT_SYSTEM, f"ITEM:\n{text}", Label, self.usage, effort="low").model_dump())

    def margin(self, text: str) -> dict:
        return self._cached("margin", text, lambda: parse_claude(
            CLASSIFY_MODEL, MARGIN_SYSTEM, f"ITEM:\n{text}", Margin, self.usage, effort="low").model_dump())

    def label(self, text: str) -> dict:
        """{'type', 'hard', 'why'}: hard = goes to the exact-preservation lane."""
        one = self.oneshot(text)
        typ = one["type"]
        if self.variant == "margin":
            m = self.margin(text)
            if m["margin"] > MARGIN_THRESHOLD:
                typ = "constraint"
            elif typ == "constraint":
                typ = "belief"  # the margin overrules the one-shot call on constraint membership
            why = f"margin {m['margin']:.2f}"
        else:
            why = f"conf {one['confidence']:.2f}"
        abstain = one["confidence"] < ABSTAIN_BELOW
        if abstain:
            typ = "constraint"
        return {"type": typ, "hard": typ in ("constraint", "procedure"), "abstain": abstain, "why": why}

    def save(self) -> None:
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.cache, indent=0, sort_keys=True))


assert set(Label.model_fields["type"].annotation.__args__) == set(TYPES)
