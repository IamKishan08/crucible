"""Pydantic schemas for structured LLM outputs."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Requirement(BaseModel):
    id: str = Field(description="REQ-1, REQ-2, ...")
    text: str = Field(description="One atomic, testable requirement. Quote exact names, defaults and messages.")


class Example(BaseModel):
    title: str
    code: str = Field(description="Python or shell snippet")
    output: str = Field(description="Exact expected output / result")


class Spec(BaseModel):
    title: str = Field(description="Imperative feature title, e.g. 'Add a Duration parameter type'")
    summary: str = Field(description="One sentence summary")
    context: str = Field(description="Which Click component, and why a user wants this (1 paragraph)")
    requirements: list[Requirement]
    examples: list[Example]
    public_api: list[str] = Field(description="Exact new/changed public names and signatures")
    non_goals: list[str]
    touched_modules: list[str] = Field(description="Click source files expected to change, e.g. src/click/types.py")


class TestFile(BaseModel):
    content: str = Field(description="Complete pytest module source")
    notes: str = Field(default="", description="Short note on coverage")


class TestRepair(BaseModel):
    verdict: str = Field(description="'fix_tests' if the tests are wrong or unfair w.r.t. the spec, "
                                     "'solution_wrong' if the reference solution violates the spec")
    reason: str
    content: str = Field(default="", description="Complete corrected pytest module (required for fix_tests)")


class Behaviour(BaseModel):
    id: str
    text: str


class BehaviourList(BaseModel):
    behaviours: list[Behaviour]


class AssertionJudgement(BaseModel):
    test: str
    assertion: str
    supported_by: list[str] = Field(description="Behaviour ids / REQ ids that justify this assertion; empty if none")
    fair: bool


class SpecCheck(BaseModel):
    judgements: list[AssertionJudgement]


class NoveltyVerdict(BaseModel):
    exists_upstream: bool
    reason: str
