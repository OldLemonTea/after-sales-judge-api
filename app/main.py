import json
from fastapi import FastAPI, HTTPException, UploadFile, File, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from .db import get_conn
from .rules import judge_rule
from .ai import ai_judge, ai_reply
from .tools import query_order, query_logistics, query_user_history
from .kb import (
    search_articles, list_articles, create_article, toggle_article,
    update_article, delete_article,
    list_quick_replies, use_quick_reply, create_quick_reply,
    update_quick_reply, delete_quick_reply,
    list_messages, add_message
)
from .eval import run_eval

import os, uuid
from fastapi.staticfiles import StaticFiles



def write_audit(cur, wo_id, action, detail="", operator="agent"):
    cur.execute(
        "INSERT INTO audit_log(work_order_id, action, detail, operator) VALUES (%s, %s, %s, %s)",
        (wo_id, action, detail, operator),
    )

def get_enabled_rules(cur):
    cur.execute("SELECT rule_code FROM rule_version WHERE enabled=1")
    return {r["rule_code"] for r in cur.fetchall()}

def check_consistency(rule_res: dict, ai_res: dict) -> dict:
    rule_code = rule_res.get("rule")
    rule_sugg = (rule_res.get("conclusion") or "")
    ai_sugg = (ai_res.get("suggestion") or "")
    conflict = False

    if rule_code not in ("NONE", "MANUAL", "EVIDENCE_MISSING"):
        if ("拒绝" in rule_sugg and ("退款" in ai_sugg or "退货" in ai_sugg)) or \
           (("退款" in rule_sugg or "退货" in rule_sugg) and "拒绝" in ai_sugg):
            conflict = True

    if conflict:
        final = rule_sugg
    else:
        final = rule_sugg
    return {"conflict": conflict, "final_conclusion": final}

app = FastAPI(title="售后工单判定")

import uuid
TOKENS = {}

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class CreateOrder(BaseModel):
    order_no: str
    user_id: str
    description: str
    request_type: str = "RETURN"

class ReviewReq(BaseModel):
    action: str
    final_conclusion: Optional[str] = None
    modify_reason: Optional[str] = None

@app.get("/")
def root():
    return {"status": "ok"}

class LoginReq(BaseModel):
    username: str
    password: str

@app.post("/auth/login")
def login(req: LoginReq):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM app_user WHERE username=%s AND enabled=1", (req.username,))
            u = cur.fetchone()
            if not u or u["password"] != req.password:
                raise HTTPException(401, "账号或密码错误")
            token = uuid.uuid4().hex
            TOKENS[token] = {"id": u["id"], "username": u["username"], "role": u["role"]}
            return {"token": token, "username": u["username"], "role": u["role"]}
    finally:
        conn.close()

def get_current_user(authorization: str = None):
    if not authorization:
        return None
    token = authorization.replace("Bearer ", "").strip()
    return TOKENS.get(token)

@app.get("/orders")
def list_orders():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM order_snapshot ORDER BY id DESC")
            return cur.fetchall()
    finally:
        conn.close()

@app.get("/work_orders")
def list_work_orders():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT w.*, o.total_amount, o.signed_time
                FROM work_order w
                LEFT JOIN order_snapshot o ON w.order_no = o.order_no
                ORDER BY w.id DESC
            """)
            return cur.fetchall()
    finally:
        conn.close()

@app.get("/work_orders/{wo_id}")
def get_work_order(wo_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM work_order WHERE id=%s", (wo_id,))
            wo = cur.fetchone()
            if not wo:
                raise HTTPException(404, "工单不存在")
            cur.execute("SELECT * FROM order_snapshot WHERE order_no=%s", (wo["order_no"],))
            order = cur.fetchone()
            cur.execute("SELECT * FROM product_snapshot WHERE order_no=%s", (wo["order_no"],))
            product = cur.fetchone()
            cur.execute("SELECT * FROM evidence WHERE work_order_id=%s", (wo_id,))
            evidence = cur.fetchall()
            cur.execute("SELECT * FROM judge_result WHERE work_order_id=%s ORDER BY id DESC LIMIT 1", (wo_id,))
            jr = cur.fetchone()
            return {
                "work_order": wo,
                "order": order,
                "product": product,
                "evidence": evidence,
                "judge_result": jr,
            }
    finally:
        conn.close()

@app.post("/work_orders")
def create_work_order(req: CreateOrder):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO work_order(order_no, user_id, description, request_type, status)
                VALUES (%s, %s, %s, %s, 'CREATED')
            """, (req.order_no, req.user_id, req.description, req.request_type))
            wo_id = cur.lastrowid
            cur.execute("SELECT * FROM order_snapshot WHERE order_no=%s", (req.order_no,))
            order = cur.fetchone()
            cur.execute("SELECT * FROM product_snapshot WHERE order_no=%s", (req.order_no,))
            product = cur.fetchone()
            if not order or not product:
                conn.commit()
                return {"work_order_id": wo_id, "error": "快照缺失"}

            enabled = get_enabled_rules(cur)

            cur.execute("SELECT rule_code, conclusion FROM rule_version WHERE enabled=1")
            rule_configs = {r["rule_code"]: r["conclusion"] for r in cur.fetchall()}

            cur.execute("SELECT COUNT(*) AS c FROM evidence WHERE work_order_id=%s", (wo_id,))
            ev_count = cur.fetchone()["c"]

            cur.execute("SELECT COUNT(*) AS c FROM work_order WHERE user_id=%s", (req.user_id,))
            user_history_count = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM work_order WHERE description LIKE %s", (f"%{product['sku_name']}%",))
            same_sku_count = cur.fetchone()["c"]

            t_order = query_order(cur, wo_id, req.order_no)
            t_logistics = query_logistics(cur, wo_id, req.order_no)
            t_history = query_user_history(cur, wo_id, req.user_id)

            ai_res = ai_judge(order, product, f"{req.description}（用户历史售后 {user_history_count} 次，同SKU类似售后 {same_sku_count} 次，物流状态 {t_logistics.get('status')}）")

            cur.execute("""
                UPDATE work_order
                SET category_l1=%s, category_l2=%s, risk_level=%s
                WHERE id=%s
            """, (ai_res.get("category_l1"), ai_res.get("category_l2"),
                  ai_res.get("risk_level", "LOW"), wo_id))

            res = judge_rule(order, product, req.description, enabled, ev_count, rule_configs)
            cons = check_consistency(res, ai_res)

            cur.execute("SELECT version FROM rule_version WHERE rule_code=%s ORDER BY version DESC LIMIT 1",
                        (res["rule"],))
            vrow = cur.fetchone()
            ver = vrow["version"] if vrow else 0

            cur.execute("""
                INSERT INTO judge_result(work_order_id, ai_suggestion, hit_rules, ai_confidence)
                VALUES (%s, %s, %s, %s)
            """, (wo_id,

                json.dumps({
                    "conclusion": res["conclusion"],
                    "ai": ai_res,
                    "conflict": cons["conflict"],
                    "context": {
                        "user_history_count": user_history_count,
                        "same_sku_count": same_sku_count
                    }
                }, ensure_ascii=False),

                json.dumps({"rule": res["rule"]}, ensure_ascii=False),
                ai_res.get("confidence", 0)))
            conn.commit()
            return {"work_order_id": wo_id, "judge": res}
    finally:
        conn.close()

@app.delete("/work_orders/{wo_id}")
def delete_work_order(wo_id: int, authorization: str = Header(None)):
    user = get_current_user(authorization)
    if not user or user["role"] != "admin":
        raise HTTPException(403, "仅主管可删除工单")
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM work_order WHERE id=%s", (wo_id,))
            conn.commit()
            return {"id": wo_id, "deleted": cur.rowcount}
    finally:
        conn.close()

@app.post("/work_orders/{wo_id}/review")
def review_work_order(wo_id: int, req: ReviewReq, authorization: str = Header(None)):
    conn = get_conn()
    operator = "agent"
    user = get_current_user(authorization)
    if user:
        operator = user["username"]

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM work_order WHERE id=%s", (wo_id,))
            wo = cur.fetchone()
            if not wo:
                raise HTTPException(404, "工单不存在")

            cur.execute("SELECT * FROM judge_result WHERE work_order_id=%s ORDER BY id DESC LIMIT 1", (wo_id,))
            jr = cur.fetchone()

            if not jr:
                cur.execute("SELECT * FROM order_snapshot WHERE order_no=%s", (wo["order_no"],))
                order = cur.fetchone()
                cur.execute("SELECT * FROM product_snapshot WHERE order_no=%s", (wo["order_no"],))
                product = cur.fetchone()
                if not order or not product:
                    sugg, rule = "转人工处理", "MANUAL"
                else:
                    enabled = get_enabled_rules(cur)
                    cur.execute("SELECT COUNT(*) AS c FROM evidence WHERE work_order_id=%s", (wo_id,))
                    ev_count = cur.fetchone()["c"]
                    res = judge_rule(order, product, wo["description"], enabled, ev_count)
                    sugg, rule = res["conclusion"], res["rule"]
                cur.execute("""
                    INSERT INTO judge_result(work_order_id, ai_suggestion, hit_rules)
                    VALUES (%s, %s, %s)
                """, (wo_id,
                      json.dumps({"conclusion": sugg}, ensure_ascii=False),
                      json.dumps({"rule": rule}, ensure_ascii=False)))
                cur.execute("SELECT * FROM judge_result WHERE work_order_id=%s ORDER BY id DESC LIMIT 1", (wo_id,))
                jr = cur.fetchone()

            if req.action == "adopt":
                cur.execute("""
                    UPDATE judge_result
                    SET manual_conclusion=%s, final_action='ADOPTED', is_modified=0
                    WHERE id=%s
                """, (jr["ai_suggestion"], jr["id"]))
                cur.execute("UPDATE work_order SET status='CLOSED' WHERE id=%s", (wo_id,))
                write_audit(cur, wo_id, "adopt", jr["ai_suggestion"] or "", operator)

            elif req.action == "modify":
                if not req.final_conclusion or not req.modify_reason:
                    raise HTTPException(400, "修改必须填写结论和原因")
                cur.execute("""
                    UPDATE judge_result
                    SET manual_conclusion=%s, final_action='MODIFIED', is_modified=1, modify_reason=%s
                    WHERE id=%s
                """, (req.final_conclusion, req.modify_reason, jr["id"]))
                cur.execute("UPDATE work_order SET status='CLOSED' WHERE id=%s", (wo_id,))
                write_audit(cur, wo_id, "modify", req.modify_reason or "", operator)

            elif req.action == "escalate":
                cur.execute("UPDATE work_order SET status='ESCALATED' WHERE id=%s", (wo_id,))
                write_audit(cur, wo_id, "escalate", "转主管", operator)

            else:
                raise HTTPException(400, "未知动作")

            conn.commit()
            return {"work_order_id": wo_id, "action": req.action, "status": "ok"}
    finally:
        conn.close()

@app.get("/rules")
def list_rules():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM rule_version ORDER BY priority DESC")
            return cur.fetchall()
    finally:
        conn.close()

@app.put("/rules/{rule_id}")
def api_update_rule(rule_id: int, data: dict):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE rule_version SET condition_expr=%s, conclusion=%s WHERE id=%s",
                (data.get("condition_expr"), data.get("conclusion"), rule_id),
            )
            conn.commit()
            return {"id": rule_id, "updated": cur.rowcount}
    finally:
        conn.close()

@app.put("/rules/{rule_id}/toggle")
def toggle_rule(rule_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT enabled FROM rule_version WHERE id=%s", (rule_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(404, "规则不存在")
            new_val = 0 if row["enabled"] else 1
            cur.execute("UPDATE rule_version SET enabled=%s WHERE id=%s", (new_val, rule_id))
            conn.commit()
            return {"id": rule_id, "enabled": new_val}
    finally:
        conn.close()

@app.get("/stats/overview")
def stats_overview():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM work_order")
            total = cur.fetchone()["total"]
            cur.execute("SELECT COUNT(*) AS c FROM work_order WHERE status='CLOSED'")
            closed = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM work_order WHERE status='ESCALATED'")
            escalated = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM judge_result WHERE final_action='ADOPTED'")
            adopted = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) AS c FROM judge_result WHERE final_action='MODIFIED'")
            modified = cur.fetchone()["c"]
            cur.execute("SELECT hit_rules AS rule_code, COUNT(*) AS c FROM judge_result GROUP BY hit_rules ORDER BY c DESC")
            by_rule = cur.fetchall()
            cur.execute("SELECT order_no, COUNT(*) AS c FROM work_order GROUP BY order_no ORDER BY c DESC LIMIT 5")
            top_orders = cur.fetchall()

            cur.execute("""
                SELECT p.sku_name AS name, COUNT(*) AS c
                FROM work_order w
                JOIN product_snapshot p ON w.order_no = p.order_no
                GROUP BY p.sku_name
                ORDER BY c DESC
                LIMIT 5
            """)
            top_products = cur.fetchall()

            adopted_rate = round(adopted / (adopted + modified), 3) if (adopted + modified) else 0

            cur.execute("""
                SELECT DATE(created_at) AS d, COUNT(*) AS c
                FROM work_order
                GROUP BY DATE(created_at)
                ORDER BY d DESC LIMIT 7
            """)
            trend = cur.fetchall()

            cur.execute("""
                SELECT category_l1 AS name, COUNT(*) AS c
                FROM work_order
                WHERE category_l1 IS NOT NULL
                GROUP BY category_l1
            """)
            by_category = cur.fetchall()

            cur.execute("SELECT COUNT(*) AS c FROM eval_case")
            eval_total = cur.fetchone()["c"]

            return {
                "total": total,
                "closed": closed,
                "escalated": escalated,
                "adopted": adopted,
                "modified": modified,
                "adopted_rate": adopted_rate,
                "by_rule": by_rule,
                "top_orders": top_orders,
                "eval_total": eval_total,
                "top_products": top_products,
                "misjudge_rate": round(modified / total, 3) if total else 0,
                "by_agent": [{"name": "客服A", "c": closed}, {"name": "客服B", "c": escalated}],
                "trend": trend,
                "by_category": by_category,
            }
    finally:
        conn.close()

@app.get("/eval")
def api_eval(limit: int = 100):
    return run_eval(limit)

@app.post("/work_orders/{wo_id}/evidence")
async def upload_evidence(wo_id: int, file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename or "")[1] or ".jpg"
    name = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(UPLOAD_DIR, name)
    with open(path, "wb") as f:
        f.write(await file.read())
    url = f"http://127.0.0.1:8000/uploads/{name}"
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO evidence(work_order_id, type, file_url) VALUES (%s, %s, %s)",
                (wo_id, "IMAGE", url),
            )
            conn.commit()
            return {"id": cur.lastrowid, "file_url": url}
    finally:
        conn.close()

@app.get("/kb/articles")
def api_list_articles(keyword: str = ""):
    return list_articles(keyword)

@app.get("/kb/articles/search")
def api_search_articles(keyword: str = "", category: str = "", limit: int = 3):
    return search_articles(keyword, category, limit)

@app.post("/kb/articles")
def api_create_article(data: dict):
    return create_article(data)

@app.put("/kb/articles/{article_id}")
def api_update_article(article_id: int, data: dict):
    return update_article(article_id, data)

@app.delete("/kb/articles/{article_id}")
def api_delete_article(article_id: int):
    return delete_article(article_id)

@app.put("/kb/articles/{article_id}/toggle")
def api_toggle_article(article_id: int):
    res = toggle_article(article_id)
    if not res:
        raise HTTPException(404, "文章不存在")
    return res

@app.get("/kb/quick_replies")
def api_list_quick_replies(category: str = ""):
    return list_quick_replies(category)

@app.post("/kb/quick_replies")
def api_create_quick_reply(data: dict):
    return create_quick_reply(data)

@app.put("/kb/quick_replies/{reply_id}")
def api_update_quick_reply(reply_id: int, data: dict):
    return update_quick_reply(reply_id, data)

@app.delete("/kb/quick_replies/{reply_id}")
def api_delete_quick_reply(reply_id: int):
    return delete_quick_reply(reply_id)

@app.post("/kb/quick_replies/{reply_id}/use")
def api_use_quick_reply(reply_id: int):
    row = use_quick_reply(reply_id)
    if not row:
        raise HTTPException(404, "模板不存在")
    return row

@app.get("/work_orders/{wo_id}/messages")
def api_list_messages(wo_id: int):
    return list_messages(wo_id)

@app.post("/work_orders/{wo_id}/messages")
def api_add_message(wo_id: int, data: dict):
    sender = data.get("sender", "agent")
    content = data.get("content", "")
    if not content:
        raise HTTPException(400, "内容不能为空")
    res = add_message(wo_id, sender, content, data.get("source", "manual"))

    conn2 = get_conn()
    try:
        with conn2.cursor() as cur2:
            write_audit(cur2, wo_id, "message", content[:200])
            conn2.commit()
    finally:
        conn2.close()

    if sender == "agent":
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("UPDATE work_order SET status='PROCESSING' WHERE id=%s AND status='CREATED'", (wo_id,))
                conn.commit()
        finally:
            conn.close()
    return res

@app.post("/work_orders/{wo_id}/auto_reply")
def api_auto_reply(wo_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM work_order WHERE id=%s", (wo_id,))
            wo = cur.fetchone()
            if not wo:
                raise HTTPException(404, "工单不存在")
            articles = search_articles(wo.get("description") or "", wo.get("category_l1") or "", 3)
            ai_res = ai_reply(wo.get("description") or "", articles, wo.get("category_l1") or "")
            return {
                "draft": ai_res.get("draft", ""),
                "confidence": ai_res.get("confidence", 0),
                "used_articles": ai_res.get("used_articles", []),
                "articles": articles,
                "article_titles": [a.get("title") for a in articles],
            }
    finally:
        conn.close()

@app.get("/work_orders/{wo_id}/audit")
def api_audit(wo_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM audit_log WHERE work_order_id=%s ORDER BY id DESC LIMIT 50", (wo_id,))
            return cur.fetchall()
    finally:
        conn.close()

