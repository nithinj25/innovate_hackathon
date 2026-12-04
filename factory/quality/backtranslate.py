"""Instruction coverage: is every spec behaviour stated in instruction.md?

A judge model reads only the instruction and the behaviour list and, for each behaviour,
quotes the instruction text that states it (or says it is missing). Code then checks every
quote occurs verbatim in the instruction (whitespace-normalised), so a behaviour counts as
covered only with real evidence. Coverage below 1.0 means the solver could not know a rule
the hidden tests check.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import Field

from ..llm import LLM
from ..schemas import Strict


class Evidence(Strict):
    behaviour: str
    covered: bool
    quotes: list[str] = Field(description="Exact excerpts of the instruction; empty if not covered")


class Coverage(Strict):
    items: list[Evidence]


@dataclass
class CoverageReport:
    covered: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    bad_quotes: list[str] = field(default_factory=list)

    @property
    def rate(self) -> float:
        total = len(self.covered) + len(self.missing)
        return len(self.covered) / total if total else 0.0


def _norm(text: str) -> str:
    text = re.sub(r"[`*_|>#]", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def coverage(instruction: str, behaviours: dict[str, str], llm: LLM) -> CoverageReport:
    listing = "\n".join(f"{k}: {v}" for k, v in behaviours.items())

    def complete(value: Coverage) -> list[str]:
        missing = set(behaviours) - {e.behaviour for e in value.items}
        return [f"no entry for {sorted(missing)}"] if missing else []

    answer = llm.json(
        "judge",
        "You check whether a feature request states every rule that hidden tests will check. "
        "For each behaviour, decide whether the request states it or it follows directly "
        "and unambiguously from what is stated. If so, quote the exact excerpt(s) of the "
        "request, copied character for character (short excerpts are best). If a detail the "
        "behaviour needs (a value, a message, an exit code, a default) is absent, it is not "
        "covered. Be strict.",
        f"# Feature request\n\n{instruction}\n\n# Behaviours\n\n{listing}",
        Coverage, complete,
    )
    text = _norm(instruction)
    report = CoverageReport()
    for e in answer.items:
        if e.behaviour not in behaviours:
            continue
        bad = [q for q in e.quotes if _norm(q) not in text]
        report.bad_quotes += [f"{e.behaviour}: {q!r}" for q in bad]
        if e.covered and e.quotes and not bad:
            report.covered.append(e.behaviour)
        else:
            report.missing.append(e.behaviour)
    return report


def task_coverage(task_dir: Path, spec: dict, llm: LLM) -> CoverageReport:
    return coverage((task_dir / "instruction.md").read_text(), spec["behaviours"], llm)
