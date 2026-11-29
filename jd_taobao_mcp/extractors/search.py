from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urlparse

from playwright.async_api import Page

from .helpers import compact_text, dedupe_dicts, normalize_url, parse_price


async def extract_jd_search(page: Page, max_results: int) -> list[dict[str, Any]]:
    raw = await page.evaluate(
        """
        (limit) => {
          const clean = (value, max = 500) => {
            const text = String(value || '').replace(/\\s+/g, ' ').trim();
            return max && text.length > max ? text.slice(0, max - 1) + '…' : text;
          };
          const selectors = [
            '#J_goodsList .gl-item',
            'li.gl-item',
            '[class*="goods-list"] [class*="item"]',
            '[class*="product-list"] [class*="item"]',
            'div[class*="item"]:has(a[href*="item.jd.com"])',
          ];
          let cards = [];
          for (const selector of selectors) {
            try {
              const found = document.querySelectorAll(selector);
              if (found.length) {
                cards = [...found];
                break;
              }
            } catch (_) {}
          }
          cards = cards.slice(0, limit);
          if (cards.length) return cards.map((card) => {
            const link = card.querySelector('.p-name a, a[href*="item.jd.com"]');
            const title = card.querySelector('.p-name em, .p-name')?.innerText || link?.innerText || '';
            const price = card.querySelector('.p-price i, .p-price, [class*="price"]')?.innerText || '';
            const shop = card.querySelector('.p-shop a, .p-shop, [class*="shop"]')?.innerText || '';
            const comment = card.querySelector('.p-commit a, .p-commit')?.innerText || '';
            const image = card.querySelector('img');
            return {
              title,
              price_text: price,
              shop,
              comment_text: comment,
              url: link?.href || '',
              image: image?.getAttribute('data-lazy-img') || image?.getAttribute('data-img') || image?.src || ''
            };
          });
          const out = [];
          const seen = new Set();
          for (const link of document.querySelectorAll('a[href*="chat.jd.com"][href*="pid="]')) {
            try {
              const url = new URL(link.href);
              const pid = url.searchParams.get('pid');
              if (!pid || seen.has(pid)) continue;
              const title = clean(url.searchParams.get('wname') || link.getAttribute('title') || link.innerText, 300);
              if (!title) continue;
              seen.add(pid);
              out.push({
                title,
                price_text: '',
                shop: clean(url.searchParams.get('seller'), 120),
                comment_text: clean(url.searchParams.get('commentNum'), 80),
                url: `https://item.jd.com/${pid}.html`,
                image: url.searchParams.get('imgUrl') || ''
              });
              if (out.length >= limit) break;
            } catch (_) {}
          }
          return out;
        }
        """,
        max_results,
    )
    items: list[dict[str, Any]] = []
    for item in raw:
        title = compact_text(item.get("title"), 300)
        url = normalize_url(page.url, item.get("url"))
        if not title or not url:
            continue
        items.append(
            {
                "platform": "jd",
                "title": title,
                "price": parse_price(item.get("price_text")),
                "price_text": compact_text(item.get("price_text"), 80),
                "shop": compact_text(item.get("shop"), 120),
                "comment_text": compact_text(item.get("comment_text"), 80),
                "url": url,
                "product_url": url,
                "image": normalize_url(page.url, item.get("image")),
            }
        )
    if items:
        return dedupe_dicts(items, "url")[:max_results]
    return await _fallback_product_links(page, "jd", max_results)


_TAOBAO_DETAIL_LINK = (
    r"item\.taobao\.com/item\.htm|detail\.tmall\.com/item\.htm|new\.m\.taobao\.com/detail\.htm"
    r"|item\.m\.taobao\.com/item\.htm|main\.m\.taobao\.com/detail/"
)


async def extract_taobao_search(page: Page, max_results: int) -> list[dict[str, Any]]:
    raw = await page.evaluate(
        r"""
        ({limit, pattern}) => {
          const re = new RegExp(pattern);
          const isDetail = (a) => re.test(a.href);
          const idOf = (href) => { try { return new URL(href).searchParams.get('id') || href; } catch (_) { return href; } };
          const links = [...document.querySelectorAll('a[href]')].filter(isDetail);
          const seen = new Set();
          const out = [];
          for (const link of links) {
            const id = idOf(link.href);
            if (seen.has(id)) continue;
            seen.add(id);
            // Widest ancestor that still holds only this product: the whole card incl. shop row.
            let card = link;
            while (card.parentElement && card.parentElement !== document.body) {
              const ids = new Set([...card.parentElement.querySelectorAll('a[href]')].filter(isDetail).map(a => idOf(a.href)));
              if (ids.size > 1) break;
              card = card.parentElement;
            }
            const text = (card.innerText || link.innerText || '').trim();
            if (!text) continue;
            const image = card.querySelector('img') || link.querySelector('img');
            out.push({
              url: link.href,
              title: link.getAttribute('title') || (link.innerText || '').trim().split('\n')[0] || image?.getAttribute('alt') || '',
              card_text: text,
              image: image?.getAttribute('data-src') || image?.getAttribute('data-ks-lazyload') || image?.getAttribute('src') || ''
            });
            if (out.length >= limit) break;
          }
          return out;
        }
        """,
        {"limit": max_results * 3, "pattern": _TAOBAO_DETAIL_LINK},
    )
    items: list[dict[str, Any]] = []
    for item in raw:
        lines = [line.strip() for line in str(item.get("card_text") or "").split("\n") if line.strip()]
        card_text = compact_text(" ".join(lines), 600)
        title = compact_text(item.get("title"), 300)
        if not title or len(title) < 2:
            title = compact_text(card_text.split(" ¥")[0], 300)
        url = canonical_taobao_item_url(normalize_url(page.url, item.get("url")))
        if not title or not url:
            continue
        price_text = _first_price_text(card_text)
        sales = re.search(r"([0-9.]+万?\+?)\s*人(?:付款|收货|购买)", card_text)
        items.append(
            {
                "platform": "taobao",
                "item_id": parse_qs(urlparse(url).query).get("id", [""])[0],
                "title": title,
                "price": parse_price(price_text or card_text),
                "price_text": price_text,
                "shop": _shop_from_card_lines(lines),
                "sales_text": sales.group(0) if sales else "",
                "comment_text": "",
                "url": url,
                "product_url": url,
                "image": normalize_url(page.url, item.get("image")),
                "card_text": card_text,
            }
        )
    if items:
        return dedupe_dicts(items, "url")[:max_results]
    return await _fallback_product_links(page, "taobao", max_results)


def canonical_taobao_item_url(url: str | None) -> str | None:
    """Reduce search links (which carry session id, address and GPS params) to item id only."""
    if not url:
        return url
    item_id = parse_qs(urlparse(url).query).get("id", [""])[0]
    if not item_id.isdigit():
        return url
    host = "detail.tmall.com" if "tmall.com" in (urlparse(url).hostname or "") else "item.taobao.com"
    return f"https://{host}/item.htm?id={item_id}"


_SHOP_SUFFIX_RE = re.compile(r"(旗舰店|专卖店|专营店|官方店|企业店|超市|店铺|小店|店)$")
_CARD_NOISE = {"进店", "包邮", "优选店铺", "买过的店", "全球购", "公益宝贝", "24小时内发", "48小时内发"}


def _shop_from_card_lines(lines: list[str]) -> str:
    candidates = [line for line in lines if line not in _CARD_NOISE and "¥" not in line and "人付款" not in line]
    for line in reversed(candidates):
        if _SHOP_SUFFIX_RE.search(line) and len(line) <= 40:
            return line
    tail = [line for line in lines[-2:] if line not in _CARD_NOISE]
    return tail[-1] if tail and len(tail[-1]) <= 40 else ""


def _first_price_text(text: str) -> str:
    if not text:
        return ""
    match = re.search(r"(?:¥|￥|RMB|CNY)\s*([0-9]+(?:\s*\.\s*[0-9]{1,2})?)", text)
    if match:
        return "¥" + re.sub(r"\s+", "", match.group(1))
    for token in text.split(" "):
        if token.startswith(("¥", "￥")):
            return token[:80]
    return ""


async def _fallback_product_links(
    page: Page, platform: str, max_results: int
) -> list[dict[str, Any]]:
    pattern = (
        "item.jd.com"
        if platform == "jd"
        else _TAOBAO_DETAIL_LINK
    )
    raw = await page.evaluate(
        """
        ({pattern, limit}) => {
          const re = new RegExp(pattern);
          const out = [];
          const seen = new Set();
          for (const a of document.querySelectorAll('a[href]')) {
            if (!re.test(a.href) || seen.has(a.href)) continue;
            const text = (a.innerText || a.getAttribute('title') || a.querySelector('img')?.alt || '').trim();
            if (!text) continue;
            seen.add(a.href);
            const parentText = (a.closest('li,article,div')?.innerText || text).trim();
            out.push({url: a.href, title: text, card_text: parentText});
            if (out.length >= limit) break;
          }
          return out;
        }
        """,
        {"pattern": pattern, "limit": max_results},
    )
    fix = canonical_taobao_item_url if platform == "taobao" else (lambda url: url)
    return [
        {
            "platform": platform,
            "title": compact_text(item.get("title"), 300),
            "price": parse_price(item.get("card_text")),
            "price_text": "",
            "shop": "",
            "comment_text": "",
            "url": fix(normalize_url(page.url, item.get("url"))),
            "product_url": fix(normalize_url(page.url, item.get("url"))),
            "image": None,
            "card_text": compact_text(item.get("card_text"), 600),
        }
        for item in raw
        if item.get("url") and item.get("title")
    ]
