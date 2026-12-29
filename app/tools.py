import json
import time
from .db import get_conn

def _log(cur, wo_id, tool_name, req, resp, success, cost_ms):
    from decimal import Decimal
    from datetime import datetime, date

    def default(o):
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, (datetime, date)):
            return str(o)
        return str(o)

    cur.execute("""
        INSERT INTO tool_call_log(work_order_id, tool_name, request_params, response_summary, success, cost_ms)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (wo_id, tool_name, json.dumps(req, ensure_ascii=False, default=default),
          json.dumps(resp, ensure_ascii=False, default=default), success, cost_ms))

def query_order(cur, wo_id, order_no):
    t = time.time()
    cur.execute("SELECT * FROM order_snapshot WHERE order_no=%s", (order_no,))
    row = cur.fetchone()
    _log(cur, wo_id, "query_order", {"order_no": order_no}, row, bool(row), int((time.time()-t)*1000))
    return row

def query_logistics(cur, wo_id, order_no):
    t = time.time()
    cur.execute("SELECT status, signed_time FROM order_snapshot WHERE order_no=%s", (order_no,))
    row = cur.fetchone()
    resp = {"status": row["status"] if row else None,
            "signed_time": str(row["signed_time"]) if row and row["signed_time"] else None}
    _log(cur, wo_id, "query_logistics", {"order_no": order_no}, resp, bool(row), int((time.time()-t)*1000))
    return resp

def query_user_history(cur, wo_id, user_id):
    t = time.time()
    cur.execute("SELECT COUNT(*) AS c FROM work_order WHERE user_id=%s", (user_id,))
    cnt = cur.fetchone()["c"]
    resp = {"user_id": user_id, "history_count": cnt}
    _log(cur, wo_id, "query_user_history", {"user_id": user_id}, resp, True, int((time.time()-t)*1000))
    return resp