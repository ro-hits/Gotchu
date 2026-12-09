"""Reads store config files (one YAML file per store) from a folder."""

import re
from pathlib import Path
from typing import Any

import yaml

from gotchu.core.models import BudgetRules, Colors, RetailerConfig, UsageLimits

RETAILER_ID = re.compile(r"^[a-z0-9-]+$")


def _to_cents(value: Any) -> int | None:
    return None if value is None else round(float(value) * 100)


def _parse_limits(retailer_id: str, data: dict[str, Any]) -> UsageLimits:
    values = {key: int(value) for key, value in data.items()}
    for key, value in values.items():
        if value < 1:
            raise ValueError(f"{retailer_id}: {key} must be at least 1")
    return UsageLimits(**values)


def parse_retailer(retailer_id: str, data: dict[str, Any]) -> RetailerConfig:
    if not RETAILER_ID.match(retailer_id):
        raise ValueError(f"Bad store id {retailer_id!r}: use lowercase letters, digits and dashes")
    budget = data.get("budget") or {}
    budget_rules = BudgetRules(default_max_price_cents=_to_cents(budget.get("default_max_price")))
    if "max_results" in budget:
        budget_rules = BudgetRules(
            max_results=int(budget["max_results"]),
            default_max_price_cents=budget_rules.default_max_price_cents,
        )

    optional = {key: data[key] for key in ("currency", "greeting") if key in data}
    return RetailerConfig(
        id=retailer_id,
        name=data["name"],
        store=data["store"],
        ai=data["ai"],
        colors=Colors(**(data.get("colors") or {})),
        budget=budget_rules,
        allowed_origins=tuple(data.get("allowed_origins") or ()),
        limits=_parse_limits(retailer_id, data.get("limits") or {}),
        instructions=(data.get("instructions") or "").strip(),
        ai_model=str(data.get("ai_model") or ""),
        categories=tuple(str(c) for c in data.get("categories") or ()),
        **optional,
    )


def load_retailers(folder: Path) -> dict[str, RetailerConfig]:
    retailers = {}
    for path in sorted(folder.glob("*.yaml")):
        data = yaml.safe_load(path.read_text("utf-8")) or {}
        retailers[path.stem] = parse_retailer(path.stem, data)
    return retailers
