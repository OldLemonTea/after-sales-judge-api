from .db import get_conn
from .ai import ai_judge

DUMMY_ORDER = {
    "total_amount": 100.0,
    "order_time": "2026-12-10 10:00:00",
    "signed_time": "2026-12-12 09:00:00",
    "status": "SIGNED",
}
DUMMY_PRODUCT = {
    "sku_name": "测试商品",
    "category": "家居",
    "unit_price": 100.0,
    "is_custom": 0,
    "is_fresh": 0,
}


def run_eval(limit: int = 100) -> dict:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM eval_case ORDER BY id LIMIT %s", (limit,))
            cases = cur.fetchall()
    finally:
        conn.close()

    total = len(cases)
    correct = 0
    details = []

    for c in cases:
        ai_res = ai_judge(DUMMY_ORDER, DUMMY_PRODUCT, c["description"])
        pred = ai_res.get("category_l1") or "未知"
        ok = pred == c["expected_category"]
        if ok:
            correct += 1
        details.append({
            "description": c["description"],
            "expected": c["expected_category"],
            "predicted": pred,
            "correct": ok,
        })

    accuracy = round(correct / total, 3) if total else 0
    return {
        "total": total,
        "correct": correct,
        "accuracy": accuracy,
        "details": details,
    }