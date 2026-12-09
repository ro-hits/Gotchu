"""Reads store config files (one YAML file per store) from a folder."""

import re
from pathlib import Path
from typing import Any

import yaml

from gotchu.core.models import BudgetRules, Colors, RetailerConfig, UsageLimits

RETAILER_ID = re.compile(r"^[a-z0-9-]+$")
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _to_cents(value: Any) -> int | None:
    return None if value is None else round(float(value) * 100)


def _parse_limits(retailer_id: str, data: dict[str, Any]) -> UsageLimits:
    values = {key: int(value) for key, value in data.items()}
    for key, value in values.items():
        if value < 1:
            raise ValueError(f"{retailer_id}: {key} must be at least 1")
    return UsageLimits(**values)


def _list_setting(retailer_id: str, data: dict[str, Any], key: str) -> list[Any]:
    value = data.get(key) or []
    if not isinstance(value, list):
        raise ValueError(f"{retailer_id}: {key} must be a list")
    return value


def _text_setting(retailer_id: str, data: dict[str, Any], key: str, max_len: int) -> str:
    value = data.get(key)
    if value is not None and (isinstance(value, bool) or not isinstance(value, str | int | float)):
        raise ValueError(f"{retailer_id}: {key} must be text")
    text = str(value if value is not None else "").strip()
    if len(text) > max_len:
        raise ValueError(f"{retailer_id}: {key} must be at most {max_len} characters")
    return text


def _suggestions(retailer_id: str, data: dict[str, Any]) -> tuple[str, ...]:
    raw = _list_setting(retailer_id, data, "suggestions")
    items = tuple(text for s in raw if s is not None and (text := str(s).strip()))
    if len(items) > 4:
        raise ValueError(f"{retailer_id}: suggestions must have at most 4 items")
    for item in items:
        if len(item) > 40:
            raise ValueError(f"{retailer_id}: suggestions must be at most 40 characters each")
    return items


def _colors(retailer_id: str, data: dict[str, Any]) -> Colors:
    values = data.get("colors") or {}
    for key, value in values.items():
        if key not in Colors.__dataclass_fields__:
            raise ValueError(f"{retailer_id}: unknown color {key!r}")
        if not isinstance(value, str) or not HEX_COLOR.match(value):
            raise ValueError(
                f'{retailer_id}: colors.{key} must be a hex color like "#b58a3c" (quote it in YAML)'
            )
    return Colors(**values)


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
        colors=_colors(retailer_id, data),
        budget=budget_rules,
        allowed_origins=tuple(_list_setting(retailer_id, data, "allowed_origins")),
        limits=_parse_limits(retailer_id, data.get("limits") or {}),
        instructions=(data.get("instructions") or "").strip(),
        ai_model=str(data.get("ai_model") or ""),
        categories=tuple(str(c) for c in _list_setting(retailer_id, data, "categories")),
        assistant_name=_text_setting(retailer_id, data, "assistant_name", 30),
        nudge=_text_setting(retailer_id, data, "nudge", 60),
        suggestions=_suggestions(retailer_id, data),
        **optional,
    )


def load_retailers(folder: Path) -> dict[str, RetailerConfig]:
    retailers = {}
    for path in sorted(folder.glob("*.yaml")):
        data = yaml.safe_load(path.read_text("utf-8")) or {}
        retailers[path.stem] = parse_retailer(path.stem, data)
    return retailers
