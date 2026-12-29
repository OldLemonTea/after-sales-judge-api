import os
import json
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.getenv("ARK_API_KEY"),
    base_url=os.getenv("ARK_BASE_URL"),
)
MODEL = os.getenv("ARK_MODEL", "deepseek-v4-flash")

SYSTEM_PROMPT = """你是售后工单判定助手。根据订单、商品、问题描述，输出严格 JSON，不要多余文字。
字段：
{
  "category_l1": "质量问题/描述不符/物流问题/七天无理由/拒收/恶意售后 之一",
  "category_l2": "二级分类，简短",
  "risk_level": "LOW/MEDIUM/HIGH",
  "suggestion": "建议方案，如 退货退款/仅退款/拒绝/转协商",
  "confidence": 0到1的小数,
  "evidence": "依据，一句话",
  "script": "建议客服话术，合规，不得承诺一定",
  "reason": "判定理由"
  注意：仅当描述明确出现“频繁退款、空包、调包、骗赔”等异常行为时才可判“恶意售后”；普通的质量问题（异味、破损、不新鲜）不得判恶意售后。
}"""

def ai_judge(order, product, description: str) -> dict:
    user_prompt = f"""
订单：金额 {order.get('total_amount')}，签收时间 {order.get('signed_time')}
商品：{product.get('sku_name')}，类目 {product.get('category')}，单价 {product.get('unit_price')}，生鲜={product.get('is_fresh')}，定制品={product.get('is_custom')}
问题描述：{description}
"""
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.1,
    )
    text = resp.choices[0].message.content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    try:
        return json.loads(text)
    except Exception:
        return {
            "category_l1": "未知",
            "category_l2": "解析失败",
            "risk_level": "MEDIUM",
            "suggestion": "转人工处理",
            "confidence": 0,
            "evidence": "模型返回非 JSON",
            "script": "",
            "reason": "解析失败",
        }

def ai_reply(description: str, articles: list, category: str = "") -> dict:
    kb_text = ""
    for a in articles:
        kb_text += f"\n【{a.get('title')}】{a.get('content')}"

    prompt = f"""你是售后客服回复助手。请严格根据给定知识库内容，生成一段给客户的回复。
要求：语气礼貌、不承诺“一定/保证”，直接给处理方案。
问题描述：{description}
分类：{category}
知识库参考：{kb_text or '无'}

输出严格 JSON：
{{
  "draft": "回复内容",
  "confidence": 0到1的小数,
  "used_articles": ["引用的文章标题"]
}}"""

    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    text = resp.choices[0].message.content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    try:
        return json.loads(text)
    except Exception:
        return {
            "draft": "您好，已收到您的问题，我们会尽快核实处理。",
            "confidence": 0,
            "used_articles": [],
        }