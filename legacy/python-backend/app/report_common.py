"""报告公共结构与分组辅助：章节标题、状态顺序与按规则/状态分组。"""

from __future__ import annotations

from app import config


RULE_SECTION_TITLES: dict[str, str] = {
    "price": "价格与优惠",
    "stock": "库存与补货",
    "order": "下单与购买",
    "product": "商品与规格",
    "negative": "负面反馈",
}

STATUS_ORDER: tuple[str, ...] = tuple(config.ACTION_STATUS_LABELS.keys())


def by_rule(insights: list[dict], rule: str) -> list[dict]:
    return [item for item in insights if item["rule"] == rule]


def actions_by_status(actions: list[dict]) -> dict[str, list[dict]]:
    grouped = {status: [] for status in STATUS_ORDER}
    for action in actions:
        if action.get("status") in grouped:
            grouped[action["status"]].append(action)
    return grouped
