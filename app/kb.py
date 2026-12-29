import re
from .db import get_conn


def _tokenize(text: str):
    text = (text or "").lower()
    return set(re.findall(r"[\u4e00-\u9fa5]{2,}|[a-z0-9]+", text))


def _similarity(query: str, doc: str) -> float:
    q = _tokenize(query)
    d = _tokenize(doc)
    if not q or not d:
        return 0.0
    return len(q & d) / len(q | d)


def search_articles(keyword: str = "", category: str = "", limit: int = 3):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM kb_article WHERE enabled=1")
            rows = cur.fetchall()
            scored = []
            for r in rows:
                if category and r.get("category_l1") and r["category_l1"] != category:
                    continue
                text = f"{r.get('title','')} {r.get('content','')} {r.get('tags','')}"
                score = _similarity(keyword, text) if keyword else 0.0
                if keyword and keyword.lower() in text.lower():
                    score += 0.5
                if score > 0 or not keyword:
                    scored.append((score, r))
            scored.sort(key=lambda x: (x[0], x[1].get("hit_count", 0)), reverse=True)
            top = [r for _, r in scored[:limit]]
            for r in top:
                cur.execute("UPDATE kb_article SET hit_count=hit_count+1 WHERE id=%s", (r["id"],))
            conn.commit()
            return top
    finally:
        conn.close()


def list_articles(keyword: str = ""):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if keyword:
                like = f"%{keyword}%"
                cur.execute("""
                    SELECT * FROM kb_article
                    WHERE title LIKE %s OR content LIKE %s OR tags LIKE %s
                    ORDER BY id DESC
                """, (like, like, like))
            else:
                cur.execute("SELECT * FROM kb_article ORDER BY id DESC")
            return cur.fetchall()
    finally:
        conn.close()


def create_article(data: dict):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO kb_article(title, content, category_l1, tags, enabled)
                VALUES (%s, %s, %s, %s, %s)
            """, (data.get("title"), data.get("content"), data.get("category_l1"),
                  data.get("tags"), data.get("enabled", 1)))
            conn.commit()
            return {"id": cur.lastrowid}
    finally:
        conn.close()


def update_article(article_id: int, data: dict):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE kb_article
                SET title=%s, content=%s, category_l1=%s, tags=%s
                WHERE id=%s
            """, (data.get("title"), data.get("content"), data.get("category_l1"),
                  data.get("tags"), article_id))
            conn.commit()
            return {"id": article_id, "updated": cur.rowcount}
    finally:
        conn.close()


def delete_article(article_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM kb_article WHERE id=%s", (article_id,))
            conn.commit()
            return {"id": article_id, "deleted": cur.rowcount}
    finally:
        conn.close()


def toggle_article(article_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT enabled FROM kb_article WHERE id=%s", (article_id,))
            row = cur.fetchone()
            if not row:
                return None
            new_val = 0 if row["enabled"] else 1
            cur.execute("UPDATE kb_article SET enabled=%s WHERE id=%s", (new_val, article_id))
            conn.commit()
            return {"id": article_id, "enabled": new_val}
    finally:
        conn.close()


def list_quick_replies(category: str = ""):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if category:
                cur.execute("""
                    SELECT * FROM quick_reply
                    WHERE enabled=1 AND (category_l1=%s OR category_l1 IS NULL)
                    ORDER BY use_count DESC, id DESC
                """, (category,))
            else:
                cur.execute("SELECT * FROM quick_reply WHERE enabled=1 ORDER BY use_count DESC, id DESC")
            return cur.fetchall()
    finally:
        conn.close()


def use_quick_reply(reply_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE quick_reply SET use_count=use_count+1 WHERE id=%s", (reply_id,))
            conn.commit()
            cur.execute("SELECT * FROM quick_reply WHERE id=%s", (reply_id,))
            return cur.fetchone()
    finally:
        conn.close()


def create_quick_reply(data: dict):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO quick_reply(title, content, category_l1, enabled)
                VALUES (%s, %s, %s, %s)
            """, (data.get("title"), data.get("content"),
                  data.get("category_l1"), data.get("enabled", 1)))
            conn.commit()
            return {"id": cur.lastrowid}
    finally:
        conn.close()


def update_quick_reply(reply_id: int, data: dict):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE quick_reply
                SET title=%s, content=%s, category_l1=%s
                WHERE id=%s
            """, (data.get("title"), data.get("content"), data.get("category_l1"), reply_id))
            conn.commit()
            return {"id": reply_id, "updated": cur.rowcount}
    finally:
        conn.close()


def delete_quick_reply(reply_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM quick_reply WHERE id=%s", (reply_id,))
            conn.commit()
            return {"id": reply_id, "deleted": cur.rowcount}
    finally:
        conn.close()


def list_messages(work_order_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT * FROM work_order_message
                WHERE work_order_id=%s ORDER BY id ASC
            """, (work_order_id,))
            return cur.fetchall()
    finally:
        conn.close()


def add_message(work_order_id: int, sender: str, content: str, source: str = "manual"):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO work_order_message(work_order_id, sender, content, source)
                VALUES (%s, %s, %s, %s)
            """, (work_order_id, sender, content, source))
            conn.commit()
            return {"id": cur.lastrowid}
    finally:
        conn.close()