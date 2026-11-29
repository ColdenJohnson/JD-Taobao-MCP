from jd_taobao_mcp.extractors.taobao_api import parse_mtop_body, parse_pcdetail

DATA = {
    "item": {"itemId": "123", "title": "男士短袜 5双装", "images": ["//img.alicdn.com/a.jpg"]},
    "seller": {"shopName": "某某旗舰店", "sellerType": "B"},
    "skuBase": {
        "props": [
            {"pid": "1627207", "name": "颜色分类", "values": [
                {"vid": "1", "name": "黑色", "image": "//img.alicdn.com/black.jpg"},
                {"vid": "2", "name": "白色", "image": "//img.alicdn.com/white.jpg"},
            ]},
            {"pid": "20509", "name": "尺码", "values": [{"vid": "9", "name": "均码"}]},
        ],
        "skus": [
            {"skuId": "s1", "propPath": "1627207:1;20509:9"},
            {"skuId": "s2", "propPath": "1627207:2;20509:9"},
        ],
    },
    "skuCore": {"sku2info": {
        "0": {"price": {"priceText": "19.90"}},
        "s1": {"price": {"priceText": "19.90"}, "subPrice": {"priceText": "15.90"}, "quantity": "120", "quantityText": "有货"},
        "s2": {"price": {"priceText": "21.90"}, "quantity": "0"},
    }},
    "componentsVO": {
        "headImageVO": {"images": ["//img.alicdn.com/g1.jpg", "//img.alicdn.com/g2.jpg"]},
        "extensionInfoVO": {"infos": [{"title": "参数信息", "items": [
            {"title": "材质", "text": ["棉", "氨纶"]}, {"title": "品牌", "text": ["某某"]},
        ]}]},
        "priceVO": {"price": {"priceText": "19.90"}},
        "xx": {"vagueSellCount": "已售 1万+"},
    },
}


def test_parse_pcdetail_skus():
    out = parse_pcdetail(DATA, url="https://detail.tmall.com/item.htm?id=123")
    assert out["shop_type"] == "tmall" and out["shop"] == "某某旗舰店"
    assert out["gallery_images"][0] == "https://img.alicdn.com/g1.jpg"
    s1, s2 = out["skus"]
    assert s1["options"] == {"颜色分类": "黑色", "尺码": "均码"}
    assert s1["price"] == 15.9 and s1["stock"] == 120 and s1["image"].endswith("black.jpg")
    assert s2["price"] == 21.9 and s2["stock"] == 0
    assert {"name": "材质", "value": "棉、氨纶", "group": "参数信息"} in out["api_parameters"]
    assert out["sales_text"] == "已售 1万+"


def test_parse_jsonp():
    assert parse_mtop_body('mtopjsonp3({"api":"x","data":{}})') == {"api": "x", "data": {}}
