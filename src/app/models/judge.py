from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class JudgeVerdict(BaseModel):
    """A structured, binary verdict from an LLM judge grading one case against a rubric.

    `reasoning` is declared before `verdict` so the model writes its reasoning before
    committing to a verdict, the same reasoning-before-answer ordering `TriageResult` uses
    for `reasoning`/`confidence`.
    """

    model_config = ConfigDict(extra="forbid")

    reasoning: str = Field(min_length=1, max_length=1000)
    verdict: Literal["PASS", "FAIL"]
