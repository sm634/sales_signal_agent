"""Signal Scout: tunable configuration, deterministic scoring, gates and account roll-up.

The model classifies each item and scores four dimensions (references/sales_signifier_prompt.md §5-6).
Everything after that is Python: weighted score, per-account-state thresholds, sensitivity, the confidence,
source-trust, decay, volume and anti-signal gates, and the account roll-up. Because the expensive model output
(dimensions) is stored, an AE can re-tune weights and thresholds and see the effect instantly, without new model calls.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from monitor.clock import days_remaining, parse_date, parse_utc

PROMPT_TEMPLATE = Path(__file__).resolve().parent / "prompts" / "signal_scout.md"
COLOURS = ("green", "yellow", "red")
RANK = {"green": 1, "yellow": 2, "red": 3}
PROCUREMENT_TYPES = {"procurement", "procurement_update", "procurement_cancellation"}

SIGNAL_TYPE_LABELS = {
    "leadership_change": "Leadership change",
    "core_system": "Core system event",
    "named_programme": "Named transformation programme",
    "regulatory_deadline": "Regulatory deadline",
    "financial_pressure": "Financial pressure",
    "procurement": "Public procurement",
    "funding": "Funding availability",
    "persona_hiring": "Persona-level hiring",
    "remediation": "Remediation event",
}
DEFAULT_PERSONAS = ["CIO", "COO", "CDO", "Head of Retail", "Head of Credit", "Head of Collections",
                    "Head of Customer Service", "Head of Digital Onboarding", "Head of CRM", "CRM administrator",
                    "Loan-origination business analyst", "Process automation / RPA lead"]
DEFAULT_USE_CASES = ["CRM", "workflow automation", "no-code", "customer service", "onboarding", "loan origination",
                     "loan servicing", "internal service processes"]
SENSITIVITY_SHIFT = {"conservative": 0.2, "standard": 0.0, "aggressive": -0.2}


class Thresholds(BaseModel):
    red: float
    yellow: float

    @model_validator(mode="after")
    def _order(self):
        if not 0 <= self.yellow < self.red <= 3:
            raise ValueError("thresholds must satisfy 0 <= yellow < red <= 3")
        return self


class ScoutConfig(BaseModel):
    """Everything an account executive may tune. Defaults mirror the reference prompt."""

    sensitivity: Literal["conservative", "standard", "aggressive"] = "standard"
    weights: dict[str, float] = Field(default_factory=lambda: {"change": 0.30, "fit": 0.30, "timing": 0.20, "access": 0.20})
    thresholds: dict[str, Thresholds] = Field(default_factory=lambda: {
        "active": Thresholds(red=2.00, yellow=1.20),
        "standard": Thresholds(red=2.40, yellow=1.40),
        "dormant": Thresholds(red=2.60, yellow=1.60),
    })
    confidence_gate: float = 0.60
    volume_cap: int = 2
    anti_signal_cap: bool = True
    anti_signal_days: int = 120
    untrusted_source_cap: bool = True
    decay_days: int = 21
    context_after_days: int = 60
    dormant_after_days: int = 182
    enabled_signal_types: list[str] = Field(default_factory=lambda: list(SIGNAL_TYPE_LABELS))
    personas: list[str] = Field(default_factory=lambda: list(DEFAULT_PERSONAS))
    use_cases: list[str] = Field(default_factory=lambda: list(DEFAULT_USE_CASES))
    custom_instructions: str = ""

    @field_validator("weights")
    @classmethod
    def _weights(cls, w: dict[str, float]) -> dict[str, float]:
        keys = {"change", "fit", "timing", "access"}
        if set(w) != keys:
            raise ValueError(f"weights must have exactly {sorted(keys)}")
        if any(v < 0 for v in w.values()) or sum(w.values()) <= 0:
            raise ValueError("weights must be non-negative and not all zero")
        total = sum(w.values())
        return {k: round(v / total, 4) for k, v in w.items()}  # normalise to 100%

    @field_validator("confidence_gate")
    @classmethod
    def _conf(cls, v: float) -> float:
        if not 0 <= v <= 1:
            raise ValueError("confidence_gate must be between 0 and 1")
        return v

    def threshold(self, state: str) -> Thresholds:
        base = self.thresholds.get(state) or self.thresholds["standard"]
        shift = SENSITIVITY_SHIFT[self.sensitivity]
        return Thresholds(red=min(3.0, base.red + shift), yellow=max(0.0, min(base.yellow + shift, base.red + shift - 0.01)))

    def fingerprint(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:8]


DEFAULT_CONFIG = ScoutConfig()


# ------------------------------------------------------------------ prompt

def render_prompt(cfg: ScoutConfig) -> str:
    """Signal Scout system prompt: the reference prompt adapted to per-item assessment plus the AE's tuning."""
    t = PROMPT_TEMPLATE.read_text(encoding="utf-8")
    enabled = [SIGNAL_TYPE_LABELS[s] for s in cfg.enabled_signal_types if s in SIGNAL_TYPE_LABELS]
    disabled = [SIGNAL_TYPE_LABELS[s] for s in SIGNAL_TYPE_LABELS if s not in cfg.enabled_signal_types]
    th = {s: cfg.threshold(s) for s in ("active", "standard", "dormant")}
    repl = {
        "{{WEIGHTS}}": ", ".join(f"{k} {int(round(v * 100))}%" for k, v in cfg.weights.items()),
        "{{THRESHOLDS}}": "\n".join(f"| {s} | {th[s].red:.2f} | {th[s].yellow:.2f} |" for s in th),
        "{{SENSITIVITY}}": cfg.sensitivity,
        "{{CONFIDENCE_GATE}}": f"{cfg.confidence_gate:.2f}",
        "{{VOLUME_CAP}}": str(cfg.volume_cap),
        "{{ENABLED_TYPES}}": ", ".join(enabled) or "none",
        "{{DISABLED_TYPES}}": ", ".join(disabled) or "none",
        "{{PERSONAS}}": ", ".join(cfg.personas) or "none specified",
        "{{USE_CASES}}": ", ".join(cfg.use_cases) or "none specified",
        "{{CUSTOM}}": cfg.custom_instructions.strip() or "None.",
    }
    for k, v in repl.items():
        t = t.replace(k, v)
    return t


def prompt_version(cfg: ScoutConfig, owner_version: int | None = None) -> str:
    h = hashlib.sha256(render_prompt(cfg).encode()).hexdigest()[:8]
    return f"signal-scout-1.0+{h}" + (f" (cfg v{owner_version})" if owner_version else "")


# ------------------------------------------------------------------ scoring

def account_state(account: dict, as_of: datetime, cfg: ScoutConfig) -> str:
    if account.get("open_opportunity"):
        return "active"
    lc = parse_date(account.get("last_contact"))
    if lc is None or (as_of.date() - lc).days > cfg.dormant_after_days:
        return "dormant"
    return "standard"


def weighted_score(dims: dict, cfg: ScoutConfig) -> float:
    return round(sum(cfg.weights[k] * max(0, min(3, int(dims.get(k, 0)))) for k in cfg.weights), 2)


def _down(colour: str) -> str:
    return {"red": "yellow", "yellow": "green", "green": "green"}[colour]


def assess_item(item: dict, state: str, cfg: ScoutConfig, as_of: datetime) -> dict:
    """Colour one active item. `item` needs: category, signal_type, dimensions, confidence, trusted,
    opened_utc, last_renewed_utc, deadline. Returns colour, score, gates, effective category, close reason."""
    cat = item["category"]
    stype = item.get("signal_type") or "none"
    score = weighted_score(item.get("dimensions") or {}, cfg) if cat == "signal" else 0.0
    gates: list[str] = []
    out = {"score": score, "gates": gates, "effective": cat, "close": None}
    d = parse_date(item.get("deadline"))
    if stype in PROCUREMENT_TYPES and d is not None and days_remaining(d, as_of) < 1:
        out["close"] = f"window closed: deadline {d} passed"
        return out | {"colour": "green"}
    if cat == "anti_signal":
        age = (as_of - parse_utc(item["opened_utc"])).days
        if age > cfg.anti_signal_days:
            out["close"] = f"anti-signal lapsed after {cfg.anti_signal_days} days"
        return out | {"colour": "green"}
    if cat != "signal":
        return out | {"colour": "green"}
    base_type = "procurement" if stype in PROCUREMENT_TYPES else stype
    if base_type not in cfg.enabled_signal_types:
        gates.append(f"type '{SIGNAL_TYPE_LABELS.get(base_type, base_type)}' switched off by AE → context")
        return out | {"colour": "green", "effective": "context"}
    th = cfg.threshold(state)
    colour = "red" if score >= th.red else "yellow" if score >= th.yellow else "green"
    gates.append(f"score {score:.2f} vs {state} thresholds red {th.red:.2f} / yellow {th.yellow:.2f} → {colour}")
    if float(item.get("confidence", 1)) < cfg.confidence_gate and colour != "green":
        colour = _down(colour)
        gates.append(f"confidence {float(item['confidence']):.2f} < {cfg.confidence_gate:.2f}: downgraded to {colour}")
    if cfg.untrusted_source_cap and colour == "red" and not item.get("trusted", True):
        colour = "yellow"
        gates.append("single untrusted source (press / saved alert): capped at yellow until corroborated")
    live_window = stype in PROCUREMENT_TYPES and d is not None
    age = (as_of - parse_utc(item.get("last_renewed_utc") or item["opened_utc"])).days
    if not live_window and age > cfg.context_after_days:
        gates.append(f"no follow-up for {age} days (> {cfg.context_after_days}): decayed to context")
        return out | {"colour": "green", "effective": "context"}
    if not live_window and age > cfg.decay_days and colour != "green":
        colour = _down(colour)
        gates.append(f"no follow-up for {age} days (> {cfg.decay_days}): decayed one level to {colour}")
    return out | {"colour": colour}


def roll_up(account: dict, items: list[dict], cfg: ScoutConfig, as_of: datetime) -> dict:
    """Account verdict from its active items (§9): highest item colour after volume and anti-signal gates."""
    state = account_state(account, as_of, cfg)
    results = {it["id"]: assess_item(it, state, cfg, as_of) for it in items}
    live = [it for it in items if not results[it["id"]]["close"]]
    anti = [it for it in live if it["category"] == "anti_signal"]
    override = bool(account.get("override_anti_signal"))
    reds = sorted((it for it in live if results[it["id"]]["colour"] == "red"),
                  key=lambda it: -results[it["id"]]["score"])
    for it in reds[cfg.volume_cap:]:
        results[it["id"]]["colour"] = "yellow"
        results[it["id"]]["gates"].append(f"volume_cap: more than {cfg.volume_cap} red on this account")
    if anti and cfg.anti_signal_cap and not override:
        for it in live:
            if results[it["id"]]["colour"] == "red":
                results[it["id"]]["colour"] = "yellow"
                results[it["id"]]["gates"].append("anti-signal active on account: capped at yellow")
    signals = [it for it in live if results[it["id"]]["effective"] == "signal"]
    colour = max((results[it["id"]]["colour"] for it in signals), key=RANK.get, default="green")
    driving = max(signals, key=lambda it: (RANK[results[it["id"]]["colour"]], results[it["id"]]["score"]), default=None)
    intel = [it for it in live if results[it["id"]]["effective"] == "context"]
    if driving and colour != "green":
        narrative = f"{driving.get('event')}: {driving.get('english_summary')} {driving.get('rationale') or ''}".strip()
    elif anti:
        narrative = f"Suppress outreach: {anti[-1].get('anti_signal_note') or anti[-1].get('english_summary')}"
    elif intel:
        narrative = f"Intel only: {intel[-1].get('english_summary')}"
    else:
        narrative = "No active signal after a successful scan."
    if anti and colour != "green":
        narrative += f" Anti-signal active: {anti[-1].get('anti_signal_note') or anti[-1].get('event')}" + \
                     (" (human override in place)." if override else ".")
    return {
        "colour": colour,
        "score": max((results[it["id"]]["score"] for it in signals), default=0.0),
        "state": state,
        "frozen": bool(anti) and not override,
        "driving_item_id": driving["id"] if driving and colour != "green" else None,
        "narrative": narrative,
        "items": results,
        "thresholds": cfg.threshold(state).model_dump(),
    }


def config_from_json(data: str | dict | None) -> ScoutConfig:
    if not data:
        return ScoutConfig()
    return ScoutConfig.model_validate(json.loads(data) if isinstance(data, str) else data)
