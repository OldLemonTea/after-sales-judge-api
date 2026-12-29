from datetime import datetime

QUALITY_KEYWORDS = ["异味", "破损", "不新鲜", "故障", "坏了", "质量问题"]

def judge_rule(order, product, description, enabled_rules: set[str], evidence_count: int = 0, rule_configs: dict = None):
    now = datetime.now()
    signed = order.get("signed_time")
    days = (now - signed).days if signed else 999
    is_quality = any(k in description for k in QUALITY_KEYWORDS)

    def hit(code: str, conclusion: str, manual: bool = False):
        return {"rule": code, "conclusion": conclusion, "manual": manual}

    cfg = rule_configs or {}

    refund_cnt = order.get("refund_count_90d", 0)
    if "R004" in enabled_rules and refund_cnt >= 5:
        return hit("R004", cfg.get("R004", "高风险，强制人工"), manual=True)

    if "R006" in enabled_rules and (product.get("is_fresh") or product.get("is_custom")):
        return hit("R006", cfg.get("R006", "不支持七天无理由"))

    if "R005" in enabled_rules and days > 15:
        return hit("R005", cfg.get("R005", "拒绝，转协商"))

    if "R003" in enabled_rules and is_quality and float(product.get("unit_price", 999)) < 20:
        return hit("R003", cfg.get("R003", "建议仅退款"))

    if "R002" in enabled_rules and is_quality and days <= 15:
        return hit("R002", cfg.get("R002", "退货退款，运费商家承担"))

    if "R001" in enabled_rules and days <= 7:
        return hit("R001", cfg.get("R001", "七天无理由，运费买家承担"))

    return hit("NONE", "未命中规则，转人工", manual=True)
