"""Cost estimation and cap checks shared by the budget hook, estimate.py and ledger.py.

Money model (see config/budget.yaml):
  * Runway credits come from the monthly plan allotment. Ledger rows with
    category=runway_credits record credits AND their consumption value in usd
    (credits x usd_per_credit). They are not extra cash.
  * Every other category (subscription, other_ai_tool, voice, stock, other)
    is cash spend and counts against monthly_cap_usd.
  * Per-ad and per-brand caps are measured in usd (consumption value + cash).
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from common import fnum

PARAM_KEYS = {
    "model": ("model", "modelId", "model_id", "modelName"),
    "duration": ("duration", "durationSeconds", "duration_seconds", "seconds", "length"),
    "count": ("numImages", "num_images", "n", "count", "numOutputs", "num_outputs"),
    "text": ("text", "promptText", "script", "speechText", "input_text"),
    "audio": ("audio", "withAudio", "generateAudio", "generate_audio"),
    "resolution": ("resolution", "imageSize"),
    "draft": ("draft",),
}


class EstimateError(Exception):
    """Raised when a cost can't be estimated. Callers must fail closed."""


def _find(obj, keys):
    """Depth-first search of a nested dict/list for the first matching key."""
    if isinstance(obj, dict):
        for k in keys:
            if k in obj and obj[k] not in (None, ""):
                return obj[k]
        for v in obj.values():
            found = _find(v, keys)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find(v, keys)
            if found is not None:
                return found
    return None


def extract_params(tool_input: dict) -> dict:
    return {name: _find(tool_input, keys) for name, keys in PARAM_KEYS.items()}


def resolve_model(tool_short: str, params: dict, pricing: dict) -> str:
    if params.get("model"):
        return str(params["model"])
    for rule in pricing.get("tool_defaults", []) or []:
        if re.search(rule["tool_pattern"], tool_short, re.I):
            return rule["model"]
    raise EstimateError(
        f"Can't tell which model tool '{tool_short}' will use. Add a tool_defaults "
        "rule in config/pricing.yaml or pass a model explicitly.")


def model_spec(model: str, pricing: dict) -> dict | None:
    """Look a model up in `models` (API names) then `hosted_models` (hosted Runway MCP ids)."""
    for table in ("models", "hosted_models"):
        spec = (pricing.get(table) or {}).get(model)
        if spec is not None:
            return spec
    return None


def _rate(spec: dict, params: dict):
    """Per-unit rate, resolution-aware. Unknown resolution -> highest rate (fail expensive)."""
    rates = spec.get("rates")
    if not rates:
        return spec.get("rate")
    res = params.get("resolution")
    if str(params.get("draft")).lower() == "true" and "480p" in rates:
        res = "480p"
    if res in (None, ""):
        res = spec.get("default_resolution")
    if res in (None, ""):
        return max(float(v) for v in rates.values())
    key = str(res).lower()
    if key in {str(k).lower(): None for k in rates}:
        return float({str(k).lower(): v for k, v in rates.items()}[key])
    return max(float(v) for v in rates.values())


def estimate_credits(model: str, params: dict, pricing: dict) -> float:
    spec = model_spec(model, pricing)
    if spec is None:
        raise EstimateError(f"Model '{model}' isn't in config/pricing.yaml, so its cost is unknown.")
    if spec.get("rate") is None:
        raise EstimateError(f"Price for '{model}' is unverified (rate: null). Verify it and update pricing.yaml.")
    rate = _rate(spec, params)
    unit = spec.get("unit")
    if unit == "second":
        dur = params.get("duration") or spec.get("default_duration")
        if dur is None:
            raise EstimateError(f"No duration given for '{model}', so its cost can't be estimated.")
        audio = params.get("audio")
        audio_on = audio is None or str(audio).lower() not in ("false", "0", "no")
        r = spec.get("audio_rate", rate) if audio_on else rate
        credits = float(dur) * float(r)
    elif unit == "image":
        credits = float(params.get("count") or 1) * float(rate)
    elif unit == "chars":
        text = params.get("text")
        if not text:
            raise EstimateError(f"No text found for '{model}'; its cost is per character.")
        credits = len(str(text)) / float(spec.get("per", 1)) * float(rate)
    elif unit == "call":
        credits = float(rate)
    else:
        raise EstimateError(f"Unknown pricing unit '{unit}' for '{model}'.")
    if spec.get("text_rate") and params.get("text"):
        credits += len(str(params["text"])) / float(spec.get("text_per", 1)) * float(spec["text_rate"])
    credits = max(credits, float(spec.get("min", 0) or 0))
    return round(credits, 2)


@dataclass
class Totals:
    credits_month: float = 0.0
    cash_month: float = 0.0
    ad_usd: float = 0.0
    brand_month_usd: float = 0.0


def totals(ledger: list[dict], brand: str, ad_id: str, month: str | None = None) -> Totals:
    month = month or dt.date.today().strftime("%Y-%m")
    t = Totals()
    for r in ledger:
        if r.get("status") == "void":
            continue
        usd = fnum(r.get("usd"))
        in_month = str(r.get("date", "")).startswith(month)
        if r.get("category") == "runway_credits":
            if in_month:
                t.credits_month += fnum(r.get("credits"))
        elif in_month:
            t.cash_month += usd
        if ad_id and r.get("ad_id") == ad_id:
            t.ad_usd += usd
        if in_month and brand and r.get("brand") == brand:
            t.brand_month_usd += usd
    return t


@dataclass
class Decision:
    decision: str  # allow | ask | deny
    reasons: list[str] = field(default_factory=list)

    @property
    def reason(self) -> str:
        return " ".join(self.reasons)


def check_caps(est_credits: float, t: Totals, budget: dict, usd_per_credit: float,
               kind: str = "ad") -> Decision:
    est_usd = est_credits * usd_per_credit
    credit_cap = float(budget["monthly_credit_cap"])
    cash_cap = float(budget["monthly_cap_usd"])
    per_ad = float(budget["per_ad_cap_usd"]) if kind == "ad" else float(budget.get("per_character_cap_usd", budget["per_ad_cap_usd"]))
    per_brand = float(budget["per_brand_cap_usd"])
    reserve = float(budget.get("reserve_pct", 0.8))
    deny: list[str] = []

    if t.cash_month > cash_cap:
        deny.append(f"Monthly cash cap exceeded: ${t.cash_month:.2f} spent of ${cash_cap:.2f}.")
    if t.credits_month + est_credits > credit_cap:
        deny.append(f"Monthly credit cap: {t.credits_month:.0f} used + {est_credits:.0f} estimated "
                    f"> {credit_cap:.0f} plan credits. Buying more credits is a cash decision for Max.")
    if t.ad_usd + est_usd > per_ad:
        deny.append(f"Per-{'ad' if kind == 'ad' else 'character'} cap: ${t.ad_usd:.2f} spent + ${est_usd:.2f} "
                    f"estimated > ${per_ad:.2f}.")
    if kind == "ad" and t.brand_month_usd + est_usd > per_brand:
        deny.append(f"Per-brand monthly cap: ${t.brand_month_usd:.2f} + ${est_usd:.2f} > ${per_brand:.2f}.")
    if deny:
        return Decision("deny", deny)

    util_credits = (t.credits_month + est_credits) / credit_cap if credit_cap else 1
    util_cash = t.cash_month / cash_cap if cash_cap else 1
    if util_credits >= reserve or util_cash >= reserve:
        msg = (f"Budget reserve reached: credits at {util_credits:.0%}, cash at {util_cash:.0%} "
               f"(threshold {reserve:.0%}).")
        if budget.get("at_reserve", "ask") == "pause":
            return Decision("deny", [msg + " Policy is PAUSE."])
        return Decision("ask", [msg + f" This call is ~{est_credits:.0f} credits (${est_usd:.2f}). Max must approve."])
    return Decision("allow", [f"~{est_credits:.0f} credits (${est_usd:.2f}) within caps."])
