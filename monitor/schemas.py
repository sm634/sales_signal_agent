"""Typed contracts: Signal Scout's per-item structured output and the LangGraph pipeline state."""
from __future__ import annotations

from enum import StrEnum
from typing import Any, TypedDict

from pydantic import BaseModel, ConfigDict, Field


class Category(StrEnum):
    signal = "signal"
    context = "context"
    noise = "noise"
    anti_signal = "anti_signal"


class SignalType(StrEnum):
    leadership_change = "leadership_change"
    core_system = "core_system"
    named_programme = "named_programme"
    regulatory_deadline = "regulatory_deadline"
    financial_pressure = "financial_pressure"
    procurement = "procurement"
    procurement_update = "procurement_update"
    procurement_cancellation = "procurement_cancellation"
    funding = "funding"
    persona_hiring = "persona_hiring"
    remediation = "remediation"
    none = "none"


class UseCase(StrEnum):
    crm = "crm"
    workflow_automation = "workflow_automation"
    no_code = "no_code"
    customer_service = "customer_service"
    onboarding = "onboarding"
    loan_origination = "loan_origination"
    loan_servicing = "loan_servicing"
    internal_service = "internal_service"
    none = "none"


class AntiSignalType(StrEnum):
    acquired = "acquired"
    acquiring = "acquiring"
    layoffs_or_freeze = "layoffs_or_freeze"
    active_remediation = "active_remediation"
    competitor_deployed = "competitor_deployed"
    none = "none"


class Dimensions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    change: int = Field(description="0-3: business-as-usual (0) to clear, dated inflection (3).")
    fit: int = Field(description="0-3: unrelated (0) to directly addresses a process Creatio automates (3).")
    timing: int = Field(description="0-3: no window (0) to deadline or mandate already dated (3).")
    access: int = Field(description="0-3: anonymous (0) to named persona with authority (3).")


class ScoutItem(BaseModel):
    """Signal Scout's assessment of ONE source item. Python computes score, colour and gates from it."""

    model_config = ConfigDict(extra="forbid")

    category: Category = Field(description="signal | context | noise | anti_signal (prompt §5).")
    signal_type: SignalType = Field(description="Signal category from §5.1, or 'none' if not a signal.")
    event: str = Field(description="Short event label, e.g. 'Executive change'.")
    named_bank: str | None = Field(description="Bank named in the item exactly as written, or null.")
    evidence_quote: str = Field(description="Verbatim excerpt from the item in its original language, max 25 words.")
    english_summary: str = Field(description="One English sentence stating only the explicit fact.")
    use_case: UseCase = Field(description="Creatio use case this touches, or 'none'.")
    persona: str | None = Field(description="Buyer persona attached to the event (a role, never a person's name), or null.")
    dimensions: Dimensions
    confidence: float = Field(description="0.0-1.0 confidence in this classification.")
    rationale: str = Field(description="One sentence: why this category and these scores.")
    suggested_angle: str = Field(description="One sentence: where the AE should start, not what to say.")
    tags: list[str] = Field(description="Short tags, e.g. ['leadership', 'cost_pressure'].")
    anti_signal_type: AntiSignalType = Field(description="Anti-signal kind if category is anti_signal, else 'none'.")
    anti_signal_note: str | None = Field(description="Why outreach should be suppressed, or null.")
    needs_human_read: bool = Field(description="True when the item is ambiguous and needs human judgement.")
    human_read_reason: str | None = Field(description="Why a human must read it, or null.")
    deadline: str | None = Field(description="Calendar date written in the item (YYYY-MM-DD) for an open action window; "
                                             "null if only a relative period is given. Never compute dates.")
    linked_project: str | None = Field(description="Short English name of the programme/project, or null.")
    missing: str = Field(description="What is missing or unclear.")
    private_data_detected: bool = Field(description="True if the item contains PII or non-public internal data.")


class GraphState(TypedDict, total=False):
    run_id: str
    scope: str  # "fictional" | "real_historical" | "lab"
    as_of: str
    mode: str  # "replay" | "live"
    started_utc: str
    failed_feeds: list[str]
    feed_status: dict[str, str]
    events: list[dict[str, Any]]
    matched: list[str]
    duplicates: list[str]
    quarantined: list[str]
    references: dict[str, list[dict[str, Any]]]
    extractions: dict[str, dict[str, Any]]
    assessments: list[dict[str, Any]]
    item_ops: list[dict[str, Any]]
    items: list[dict[str, Any]]
    assessment_updates: list[Any]
    account_updates: list[dict[str, Any]]
    status_changes: list[dict[str, Any]]
    snapshots: list[dict[str, Any]]
    outbox_items: list[dict[str, Any]]
    coverage: dict[str, Any]
    discarded: dict[str, int]
    errors: list[dict[str, Any]]
    counts: dict[str, int]
