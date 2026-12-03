import json
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.logistics.service import tracking_detail
from app.logistics.signature import find_evidence


class InvestigationState(TypedDict, total=False):
    """子图只携带订单号、扫描记录、待核实事项和证据。"""

    number: str
    waybill: str
    scan: dict
    outcome: dict


def investigate(sessions, user, number: str, trace, model) -> dict:
    """在独立签收调查子图中，按最新签收证据选择下一项查询。"""
    agent = "物流调查子 Agent"

    def read_scan(state):
        def query():
            with sessions() as db:
                tracking = tracking_detail(db, user, state["number"])
            scan = next((event for event in tracking.events
                         if event.status in {"驿站代收", "已签收"}), None)
            return {"waybill": tracking.order.tracking_number,
                    "scan": scan.model_dump() if scan else {}}

        def summarize(result):
            scan = result["scan"]
            return (f"事件 #{scan['sequence']}：{scan['status']} · {scan['location']}"
                    if scan else "暂无签收记录")

        return trace.run(agent, "read_signature", query, summarize)

    def route(state):
        scan = state["scan"]
        if not scan:
            return "no_signature"
        if scan["status"] == "驿站代收" or scan["source"] == "驿站取件记录":
            return "station"
        return "proof"

    def gather(state, station):
        scan = state["scan"]
        kinds = ("station_intake", "pickup") if station else ("delivery_proof",)

        def query():
            with sessions() as db:
                rows = find_evidence(db, state["number"], scan["sequence"], kinds)
                return [{"材料编号": row.evidence_id, "类型": row.kind,
                         "地点": row.location, "说明": row.summary} for row in rows]

        evidence = trace.run(agent, "read_station_records" if station else "read_delivery_proof",
                             query, lambda rows: "；".join(
                                 f"{row['材料编号']} {row['说明']}" for row in rows
                             ) if rows else "未查到对应凭证")
        waiting = any(row["类型"] == "station_intake" for row in evidence) and not any(
            row["类型"] == "pickup" for row in evidence
        ) and scan["status"] == "驿站代收"
        return {"outcome": {
            "订单号": state["number"], "运单号": state["waybill"], "签收": scan, "凭证": evidence,
            "处理建议": ("告知驿站地点，目前记录为待取件" if waiting else
                         "结合现有证据解释，仍无法确认本人收件时建议人工核实"),
            "待核实": None if evidence else ("驿站是否实际入库或已取件" if station else "实际签收凭证"),
        }}

    def no_signature(state):
        return {"outcome": {"订单号": state["number"], "处理建议": "当前尚无签收记录"}}

    def assess(state):
        facts = state["outcome"]
        summary = trace.run(agent, "assess_signature", lambda: model.invoke([
            ("system", "你是物流调查员。用一句话概括这次签收调查能确认什么、还缺什么。"
             "只能使用给出的记录，不得把驿站代收当成买家本人收到。"),
            ("human", json.dumps(facts, ensure_ascii=False)),
        ]).text.strip(), lambda result: result or "没有生成摘要")
        return {"outcome": {**facts, "调查摘要": summary}}

    graph = StateGraph(InvestigationState)
    graph.add_node("read_signature", read_scan)
    graph.add_node("station", lambda state: gather(state, True))
    graph.add_node("proof", lambda state: gather(state, False))
    graph.add_node("no_signature", no_signature)
    graph.add_node("assess", assess)
    graph.add_edge(START, "read_signature")
    graph.add_conditional_edges("read_signature", route, ["station", "proof", "no_signature"])
    graph.add_edge("station", "assess")
    graph.add_edge("proof", "assess")
    graph.add_edge("assess", END)
    graph.add_edge("no_signature", END)
    return graph.compile().invoke({"number": number})["outcome"]
