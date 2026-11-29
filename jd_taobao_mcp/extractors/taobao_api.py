"""Parse the JSON Taobao/Tmall PC detail pages load for themselves (mtop.taobao.pcdetail.data.get).

The DOM only shows the currently selected SKU, so per-SKU prices, stock and images
come from the page's own API response, which is captured passively during navigation.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .helpers import parse_price

DETAIL_API_RE = re.compile(r"mtop\.taobao\.pcdetail\.data\.get|mtop\.taobao\.detail\.getdesc", re.I)
_JSONP_RE = re.compile(r"^[\w$.]+\((.*)\)\s*;?\s*$", re.S)


def parse_mtop_body(text: str) -> dict[str, Any] | None:
    text = text.strip()
    match = _JSONP_RE.match(text)
    if match:
        text = match.group(1)
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _img(url: Any) -> str:
    if not isinstance(url, str) or not url:
        return ""
    return "https:" + url if url.startswith("//") else url


def _price_text(node: Any) -> str:
    if isinstance(node, dict):
        return str(node.get("priceText") or node.get("priceMoney") or "")
    return ""


def _find_key(node: Any, keys: set[str], depth: int = 0) -> Any:
    if depth > 6:
        return None
    if isinstance(node, dict):
        for key, value in node.items():
            if key in keys and value not in (None, "", [], {}):
                return value
        for value in node.values():
            found = _find_key(value, keys, depth + 1)
            if found is not None:
                return found
    elif isinstance(node, list):
        for value in node[:50]:
            found = _find_key(value, keys, depth + 1)
            if found is not None:
                return found
    return None


def parse_pcdetail(data: dict[str, Any], *, url: str = "") -> dict[str, Any]:
    """Map the `data` object of mtop.taobao.pcdetail.data.get to stable output fields."""
    item = data.get("item") or {}
    seller = data.get("seller") or {}
    components = data.get("componentsVO") or {}
    sku_base = data.get("skuBase") or {}
    sku2info = (data.get("skuCore") or {}).get("sku2info") or {}

    props = []
    value_lookup: dict[str, tuple[str, str, str]] = {}
    for prop in sku_base.get("props") or []:
        values = []
        for value in prop.get("values") or []:
            key = f"{prop.get('pid')}:{value.get('vid')}"
            image = _img(value.get("image"))
            value_lookup[key] = (str(prop.get("name") or ""), str(value.get("name") or ""), image)
            values.append({"vid": str(value.get("vid") or ""), "name": value.get("name") or "", "image": image})
        props.append({"pid": str(prop.get("pid") or ""), "name": prop.get("name") or "", "values": values})

    skus = []
    for sku in sku_base.get("skus") or []:
        sku_id = str(sku.get("skuId") or "")
        info = sku2info.get(sku_id) or {}
        options: dict[str, str] = {}
        image = ""
        for part in str(sku.get("propPath") or "").split(";"):
            name, value, value_image = value_lookup.get(part, ("", "", ""))
            if name:
                options[name] = value
                image = image or value_image
        price_text = _price_text(info.get("price"))
        sub_price_text = _price_text(info.get("subPrice"))
        quantity = info.get("quantity")
        skus.append(
            {
                "sku_id": sku_id,
                "options": options,
                "price": parse_price(sub_price_text or price_text),
                "price_text": price_text,
                "promo_price_text": sub_price_text,
                "stock": int(quantity) if str(quantity or "").isdigit() else None,
                "stock_text": info.get("quantityText") or "",
                "image": image,
            }
        )

    gallery = (components.get("headImageVO") or {}).get("images") or item.get("images") or []
    parameters = []
    for group in (components.get("extensionInfoVO") or {}).get("infos") or []:
        if not isinstance(group, dict):
            continue
        for row in group.get("items") or []:
            text = row.get("text")
            value = "、".join(str(t) for t in text) if isinstance(text, list) else str(text or "")
            if row.get("title") and value:
                parameters.append({"name": row["title"], "value": value, "group": group.get("title") or ""})

    price_vo = components.get("priceVO") or {}
    default_info = sku2info.get("0") or {}
    price_text = (
        _price_text(price_vo.get("extraPrice"))
        or _price_text(price_vo.get("price"))
        or _price_text(default_info.get("subPrice"))
        or _price_text(default_info.get("price"))
    )

    shop_name = seller.get("shopName") or seller.get("sellerNick") or ""
    tmall_hint = " ".join(
        str(seller.get(k) or "") for k in ("sellerType", "shopType", "shopIcon", "shopUrl")
    ).lower()
    is_tmall = "tmall" in url.lower() or "tmall" in tmall_hint or str(seller.get("sellerType", "")).upper() == "B"
    sales = _find_key(data, {"vagueSellCount", "sellCount", "soldQuantity", "totalSoldQuantity"})

    return {
        "item_id": str(item.get("itemId") or ""),
        "title": item.get("title") or "",
        "price": parse_price(price_text),
        "price_text": price_text,
        "shop": shop_name,
        "shop_type": "tmall" if is_tmall else "taobao",
        "sales_text": str(sales or ""),
        "gallery_images": [_img(i) for i in gallery if _img(i)],
        "sku_props": props,
        "skus": skus,
        "api_parameters": parameters,
    }


def description_images_from_api(data: dict[str, Any]) -> list[str]:
    """Collect image URLs from a detail.getdesc response, whatever its exact shape."""
    found: list[str] = []
    for match in re.finditer(r"(?:https?:)?//[^\"'\s<>()]+?\.(?:jpg|jpeg|png|webp|gif)", json.dumps(data)):
        url = _img(match.group(0).replace("\\/", "/"))
        if url not in found:
            found.append(url)
    return found[:80]
