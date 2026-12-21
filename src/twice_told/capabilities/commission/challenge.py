"""Keep first impressions intact while a different practitioner answers them."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator

type Detail = Annotated[str, Field(pattern=r"\S")]


class Discovery(BaseModel):
    experience: Detail
    findings: list[Detail]
    protect: Detail


class Exchange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: Detail
    findings: list[Detail] = Field(max_length=1)


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Detail
    response: Detail


class Judgment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Detail
    possibility: Detail
    persuasion: Detail
    effect: Detail
    disposition: Literal["test", "retain-risk", "answered"]
    advice: Detail


class Priority(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    choice: Detail
    reason: Detail
    experiment: str
    protect: Detail
    reconsider_if: Detail

    @model_validator(mode="after")
    def check_selection(self, info: ValidationInfo) -> Self:
        if self.choice == "none":
            if self.experiment:
                raise ValueError("Leave experiment empty when recommending no test.")
        elif not self.experiment or not info.context or self.choice not in info.context["eligible"]:
            raise ValueError("Choose one eligible finding with a concrete test or choose none.")
        return self


class Replies[T: Answer | Judgment](BaseModel):
    replies: list[T]

    @model_validator(mode="after")
    def match_findings(self, info: ValidationInfo) -> Self:
        ids = [item.id for item in self.replies]
        if not info.context or len(set(ids)) != len(ids) or set(ids) != set(info.context["findings"]):
            raise ValueError("Reply once to every supplied finding ID and only those IDs.")
        return self
