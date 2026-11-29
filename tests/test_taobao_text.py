import json
from pathlib import Path

import pytest

from jd_taobao_mcp.extractors.taobao_text import parse_taobao_detail_text

FIXTURES = Path(__file__).parent / "fixtures"


def load(i):
    f = json.loads((FIXTURES / f"taobao_detail_{i}.json").read_text())
    return parse_taobao_detail_text(f["text"], f["url"])


@pytest.mark.parametrize(
    "i, title, shop, shop_type, price, original, sales, reviews",
    [
        (0, "hku男士防臭袜抗菌7a抑菌透气浅口袜防滑船袜袜子男款秋冬季短袜", "hku内衣旗舰店", "tmall", 117.0, 168.0, "已售 1000+", "200+"),
        (1, "雷曼哲纯棉袜子男士短袜船袜抗菌防臭运动袜夏季薄款抗起球吸汗", "雷曼哲旗舰店", "tmall", 69.0, 78.5, "已售 4000+", "500+"),
        (2, "上海Costco购 PUMA彪马男士运动毛巾袜子减震吸汗透气短袜8双", "米粒上 海Costco代购开市客会员超市", "taobao", 87.8, 92.8, "已售 200+", "100+"),
    ],
)
def test_core_fields(i, title, shop, shop_type, price, original, sales, reviews):
    o = load(i)
    assert (o["title"], o["shop"], o["shop_type"]) == (title, shop, shop_type)
    assert (o["price"], o["original_price"], o["sales_text"]) == (price, original, sales)
    assert o["review_count_text"] == reviews and o["stock_text"] == "有货"


def test_sections():
    o = load(0)
    assert o["parameters_text"].startswith("纯色 图案") and "款号 HMC3001" in o["parameters_text"]
    assert "用户评价" not in o["parameters_text"]
    assert o["options_text"].startswith("颜色分类 男士船袜(混色6双)")
    assert not o["delivery_and_guarantees"].endswith("颜色分类")
    assert o["reviews_text"].startswith("质量很好21")
    assert not load(1)["delivery_and_guarantees"].startswith("起")


def test_page_text_drops_nav_header_and_footer():
    o = load(0)
    assert "tbUSER" not in o["page_text"] and "我的淘宝" not in o["page_text"]
    assert "版权所有" not in o["page_text"]


def test_overlay_on_detail_output():
    from jd_taobao_mcp.service import _overlay_taobao_text_fields

    f = json.loads((FIXTURES / "taobao_detail_1.json").read_text())
    detail = {"url": f["url"], "title": "参数", "shop": "", "page_text_excerpt": f["text"],
              "product_parameters": [{"name": "品牌", "value": "junk"}], "specifications": ["x"]}
    _overlay_taobao_text_fields(detail)
    assert detail["title"].startswith("雷曼哲纯棉袜子") and detail["shop"] == "雷曼哲旗舰店"
    assert detail["price"] == 69.0 and detail["price_text"] == "店铺优惠后￥69起"
    assert detail["product_parameters"][0]["value"].startswith("字母/数字/文字 图案")
    assert "tbUSER" not in detail["page_text_excerpt"] and "specifications" not in detail
