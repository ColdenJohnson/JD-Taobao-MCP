"""Parse the visible text of a Taobao/Tmall PC product page (2025 SSR layout).

The page's class names are hashed and change often, but its visible text has a stable
order: shop header, parameters, reviews, Q&A, full parameter table, title + sales,
price, delivery/guarantees, purchase options. Fields are cut out of that text, and
sections that don't split cleanly into key/value pairs are returned as text for the
model to read.
"""

from __future__ import annotations

import re
from typing import Any

from .helpers import compact_text


def _between(text: str, start: str, end: str, *, from_index: int = 0) -> str:
    """Text between `start` (searched from `from_index`) and the next `end`."""
    a = text.find(start, from_index)
    if a < 0:
        return ""
    a += len(start)
    b = text.find(end, a)
    return text[a:b].strip() if b > a else ""


def parse_taobao_detail_text(text: str, url: str = "") -> dict[str, Any]:
    t = compact_text(text)
    out: dict[str, Any] = {
        "shop_type": "tmall" if "tmall.com" in url else "taobao",
    }

    shop = re.search(r"搜本店 (.+?) (\d(?:\.\d)?) (.*?) 客服 进店", t)
    if shop:
        out["shop"] = shop.group(1).strip()
        out["shop_rating"] = float(shop.group(2))
        out["shop_stats"] = shop.group(3).strip()

    sold = re.search(r" 已售 (\S+)", t)
    if sold:
        out["sales_text"] = "已售 " + sold.group(1)
        head = t[: sold.start()]
        cut = head.rfind(" 图文详情 ")
        title = head[cut + len(" 图文详情 ") :] if cut >= 0 else ""
        title = re.sub(r"^公益宝贝.*?笔。\s*", "", title)
        title = re.sub(r"^\S*榜单\s+\S*·第\d+名\s*", "", title)
        out["title"] = title.strip()

        tail = t[sold.end() :]
        price = re.search(
            r"(店铺优惠后|券后|到手价|折后|活动价)?\s*￥\s*([\d.]+)\s*(起)?"
            r"(?:\s*优惠前\s*￥\s*([\d.]+))?",
            tail,
        )
        if price:
            out["price"] = float(price.group(2))
            out["price_label"] = price.group(1) or ""
            out["price_is_from"] = bool(price.group(3))
            if price.group(4):
                out["original_price"] = float(price.group(4))
            qty = tail.find(" 数量 ")
            rest = tail[price.end() : qty if qty > 0 else None]
            rest = re.sub(r"^起\s*", "", rest.replace(" 切换大图模式", "").strip())
            split = max(rest.rfind(m) for m in ("信用卡支付", "花呗分期"))
            if split >= 0:
                marker_end = rest.find(" ", split)
                out["delivery_and_guarantees"] = rest[:split].strip()
                out["options_text"] = rest[marker_end:].strip() if marker_end > 0 else ""
            else:
                out["delivery_and_guarantees"] = rest
            stock = re.search(r" 数量 (\S+)", tail)
            if stock:
                out["stock_text"] = stock.group(1)

    reviews = re.search(r"用户评价·(\S+) (.*?) 查看全部评价", t)
    if reviews:
        out["review_count_text"] = reviews.group(1)
        out["reviews_text"] = reviews.group(2).strip()
    qa = re.search(r"问大家·(\S+) (.*?) 查看全部问答", t)
    if qa:
        out["qa_count_text"] = qa.group(1)
        out["qa_text"] = qa.group(2).strip()

    # "参数信息" appears in the tab bar first; the full table follows the last occurrence.
    last = t.rfind("参数信息 ")
    out["parameters_text"] = _between(t, "参数信息 ", " 图文详情", from_index=last) if last >= 0 else ""

    # Product region only: drops the nav header (shows the logged-in nickname) and legal footer.
    start = t.find("搜本店 ")
    end = t.find(" 数量 ")
    if start >= 0:
        stop = end + len(" 数量 ") + 6 if end > start else None
        out["page_text"] = t[start + len("搜本店 ") : stop].strip()
    return out
