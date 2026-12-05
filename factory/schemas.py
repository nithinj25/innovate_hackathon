"""Pydantic models passed between stages."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal[
    "parameter_types", "options_arguments", "commands_context", "help_errors",
    "terminal_testing",
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Idea(Strict):
    title: str
    category: Category
    summary: str
    motivation: str
    public_api: list[str]
    primary_symbol: str = Field(description="The one existing qualified name the change centres on")
    grounding_symbols: list[str] = Field(description="Existing qualified names, e.g. click.core.Option")
    observed_facts: list[str] = Field(description="Only facts seen in probe output")
    search_terms: list[str] = Field(description="Regexes that would match an existing version of this feature")
    probe: str = Field(description="Python code that uses the new API and must fail today")
    estimated_lines: int


class IdeaList(Strict):
    ideas: list[Idea]


class GrowthIdea(Idea):
    """An idea designed at one growth point (discovery.mode: growth_points)."""

    growth_point_id: str = Field(description="The id of the growth point this idea builds on")
    heuristic: str = Field(description="That growth point's heuristic")
    rationale: str = Field(description="Why this feature is the natural next step at that point")


class GrowthIdeaList(Strict):
    ideas: list[GrowthIdea]


class IdeaReview(Strict):
    """The filter model's judgement of one idea; advisory input to the code filters."""

    index: int
    bug_fix: bool = Field(description="True if this repairs behaviour that is wrong today")
    already_exists: bool = Field(description="True if click already offers this, fully or mostly")
    same_as_past_feature: str = Field(description="The past changelog entry it repeats, or empty")
    testable_offline: bool
    reason: str


class IdeaReviews(Strict):
    reviews: list[IdeaReview]


class Behaviour(Strict):
    id: str
    text: str


class Spec(Strict):
    """Dict-free, because structured outputs need fixed keys."""

    slug: str
    title: str
    category: Category
    summary: str
    motivation: str
    public_api: list[str]
    behaviours: list[Behaviour]
    defaults: list[str]
    exact_messages: list[str]
    existing_messages: list[str] = Field(description="Existing click output that tests may assert")
    in_scope: list[str]
    out_of_scope: list[str]
    observed_facts: list[str]
    grounding_symbols: list[str]
    docs_change: str

    def to_task_spec(self, task_id: str) -> dict:
        """The YAML form used by the packager and the linters."""
        data = self.model_dump()
        data["behaviours"] = {b.id: b.text for b in self.behaviours}
        return {"id": task_id, **data}


class PlannedTest(Strict):
    name: str
    behaviour: str
    kind: Literal["normal", "boundary", "error", "default"]
    description: str


class TestPlan(Strict):
    __test__ = False  # Not a pytest class.
    tests: list[PlannedTest]


class Verdict(Strict):
    ok: bool
    reason: str
    fault: Literal["none", "code", "test", "instruction", "unsure"] = "none"


class TaskRecord(BaseModel):
    """One row of the run report."""

    task_id: str
    category: str
    title: str
    status: Literal["accepted", "rejected"]
    reason: str = ""
    files: list[str] = []
    lines_added: int = 0
    attempts: int = 0
    retries: int = 0
    nop: float | None = None
    oracle: float | None = None
    tokens: int = 0
    cost: float = 0.0
    seconds: float = 0.0


class EvidenceLine(Strict):
    source: str  # file path from the repository root
    line: int
    text: str    # verbatim


class GrowthPoint(Strict):
    """A place where click is likely to grow, found by code (DISCOVERY_UPGRADE.md Part A)."""

    id: str
    heuristic: Literal["asymmetry", "generalisation", "composition_gap", "stated_limitation",
                       "recipe"]
    primary_symbol: str
    related_symbols: list[str]
    evidence: list[EvidenceLine]
    summary: str
    trend_weight: float
    interaction_degree: int
    novelty_risk: Literal["low", "high"]
    message_only: bool = False  # generalisation: every literal is a message
    score: float = 0.0
