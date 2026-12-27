"""Rank observed candidates using the existing planning model."""
import json
import os
from datetime import date, timedelta

from dotenv import load_dotenv
from openai import OpenAI

from demand_engine import POOL, SLOTS
from market_research import candidates, signals

PROMPT = """为海外收费手机壁纸站挑选未来一周的主题。只返回 JSON，键 evergreen、longtail、seasonal，
值为各组内按优先级排列的候选编号数组，每组尽量选 10 个不同编号，数量不足时选全部合适项。
只可使用输入的全局编号。优先细分需求、多来源支持、适合竖屏和九图系列的视觉题材。
避免近义堆叠和重复主体，平衡风景、抽象、插画和色彩。seasonal 是南北半球日历假设，
observed 是实际观察词，季节组优先选择不同的季节意象。signals 数字是不同描述的出现次数，不是搜索量或付费率。"""


def snapshot(data, choices, today):
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    topics, used = [], set()
    for slot in SLOTS:
        indices = data.get(slot)
        if not isinstance(indices, list):
            raise ValueError("Missing market slot")
        count = 0
        for index in indices:
            if type(index) is not int or not 0 <= index < len(choices):
                continue
            item = choices[index]
            key = tuple(sorted(item["topic"].split()))
            if item["slot"] != slot or key in used:
                continue
            topics.append(item)
            used.add(key)
            count += 1
            if count >= 12:
                break
        if count < 7:
            raise ValueError(f"Insufficient validated topics for {slot}")
    return {"created":str(today), "expires":str(today + timedelta(days=14)), "topics":topics}


def research(client, today, rows, recent):
    options = candidates(rows, today)
    options = [item for item in options if item["topic"] not in recent]
    payload = {"date":str(today), "choices":[dict(id=i, **item) for i,item in enumerate(options)]}
    messages = [{"role":"system","content":PROMPT},
                {"role":"user","content":json.dumps(payload, separators=(",",":"))}]
    for attempt in range(2):
        response = client.chat.completions.create(
            model=os.getenv("LLM_MODEL") or "deepseek-chat", messages=messages,
            response_format={"type":"json_object"}, temperature=.4)
        try:
            return snapshot(json.loads(response.choices[0].message.content or ""), options, today)
        except ValueError as exc:
            if attempt:
                raise
            messages.append({"role":"user","content":"上次输出校验失败，请重新选满每组十个有效全局编号，注意组别。"})


if __name__ == "__main__":
    load_dotenv()
    client = OpenAI(api_key=os.environ["LLM_API_KEY"], timeout=90, max_retries=1,
                    base_url=os.getenv("LLM_BASE_URL") or "https://api.deepseek.com")
    history = json.loads(POOL.with_name("history.json").read_text("utf8"))
    recent = {item.get("source_id") for item in history[-35:] if isinstance(item,dict)}
    today = date.today()
    result = research(client, today, signals(today), recent)
    temp = POOL.with_suffix(".tmp")
    temp.write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
    temp.replace(POOL)
    print("Validated market topics:",len(result["topics"]))
