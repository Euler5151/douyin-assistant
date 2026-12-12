"""选择器夹具回归测试：用脱敏 DOM 快照验证候选选择器仍可命中。"""

from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup

from app.config import CHAT_CONTAINER_SELECTORS, CHAT_ITEM_SELECTORS

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "chat_snapshot_2026-10-12.html"


def load_soup() -> BeautifulSoup:
    return BeautifulSoup(FIXTURE.read_text(encoding="utf-8"), "html.parser")


def first_hit(soup: BeautifulSoup, selectors: list[str]) -> tuple[str, list]:
    """按候选顺序返回首个命中的选择器及其元素。"""
    for selector in selectors:
        elements = soup.select(selector)
        if elements:
            return selector, elements
    return "", []


class TestContainerSelectors:
    def test_candidate_list_hits_fixture(self):
        selector, elements = first_hit(load_soup(), CHAT_CONTAINER_SELECTORS)
        assert selector, "配置中的容器候选选择器均未命中夹具"
        assert len(elements) == 1


class TestItemSelectors:
    def test_candidate_list_hits_fixture(self):
        selector, elements = first_hit(load_soup(), CHAT_ITEM_SELECTORS)
        assert selector, "配置中的评论项候选选择器均未命中夹具"
        assert len(elements) == 3

    def test_nickname_and_content_extract(self):
        soup = load_soup()
        _, items = first_hit(soup, CHAT_ITEM_SELECTORS)
        rows = []
        for item in items:
            nickname = ""
            content = ""
            for span in item.select("span"):
                text = span.get_text(strip=True)
                if (text.endswith("：") or text.endswith(":")) and span.next_element:
                    nickname = text.rstrip("：:")
                    content = span.find_next_sibling().get_text(strip=True)
                    break
            rows.append((nickname, content))
        assert rows[0] == ("示例观众01", "大家晚上好")
        assert rows[1] == ("示例观众02", "这个价格有点贵")
        assert rows[2][0] == "示例观众03"
        assert "库存还有吗" in rows[2][1]


class TestEmojiExtraction:
    def test_emoji_alt_present(self):
        soup = load_soup()
        alts = [img.get("alt") for img in soup.select("img[alt]")]
        assert "[赞]" in alts
