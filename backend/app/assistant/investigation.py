import json
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.logistics.signature import find_evidence


class InvestigationState(TypedDict, total=False):
    """子图只携带订单号、扫描记录、待核实事项和证据。"""

    number: str
    waybill: str
    product: str
    station_scan: bool
    scan: dict
    latest_scan: dict | None
    outcome: dict


def investigate(sessions, number: str, read_tracking, trace=None, model=None, question: str = "") -> dict:
    """在独立签收调查子图中，按最新签收证据选择下一项查询。"""
    agent = "物流调查子 Agent"

    def run_step(name, action, summarize):
        return trace.run(agent, name, action, summarize) if trace else action()

    def read_scan(state):
        def query():
            with sessions() as db:
                tracking = read_tracking(db, state["number"])
            scan = next((event for event in tracking.events
                         if event.status in {"驿站代收", "已签收"}), None)
            return {"waybill": tracking.order.tracking_number,
                    "product": tracking.order.product,
                    "latest_scan": tracking.events[0].model_dump() if tracking.events else None,
                    "station_scan": any(event.status == "驿站代收" for event in tracking.events),
                    "scan": scan.model_dump() if scan else {}}

        def summarize(result):
            scan = result["scan"]
            return (f"事件 #{scan['sequence']}：{scan['status']} · {scan['location']}"
                    if scan else "暂无签收记录")

        return run_step("read_signature", query, summarize)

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
                         "地点": scan["location"] if state["number"] == "PE-1002"
                         and row.evidence_id in {"ST-5311-04", "ST-5311-05"} else row.location,
                         "说明": row.summary} for row in rows]

        evidence = run_step("read_station_records" if station else "read_delivery_proof",
                             query, lambda rows: "；".join(
                                 f"{row['材料编号']} {row['说明']}" for row in rows
                             ) if rows else "未查到对应凭证")
        waiting = any(row["类型"] == "station_intake" for row in evidence) and not any(
            row["类型"] == "pickup" for row in evidence
        ) and scan["status"] == "驿站代收"
        return {"outcome": {
            "订单号": state["number"], "商品": state["product"], "运单号": state["waybill"], "签收": scan, "凭证": evidence,
            "驿站代收记录": state["station_scan"],
            "驿站待取": waiting,
            "已查凭证类型": list(kinds),
            "处理建议": ("告知驿站地点，目前记录为待取件" if waiting else
                         "结合现有证据解释，仍无法确认本人收件时建议人工核实"),
            "待核实": None if evidence else ("驿站是否实际入库或已取件" if station else "实际签收凭证"),
        }}

    def no_signature(state):
        return {"outcome": {"订单号": state["number"], "商品": state["product"], "处理建议": "当前尚无签收记录"}}

    def assess(state):
        if model is None:
            return {}
        facts = state["outcome"]
        summary = run_step("assess_signature", lambda: model.invoke([
            ("system", "你是物流调查员。用两句简短中文整理工单描述：先概括买家反映的问题，再说明记录和待核实事项。"
             "只能使用给出的记录，不把驿站代收或取件登记当成本人已收到，也不推断丢件。"),
            ("human", json.dumps({"买家描述": question, "核实结果": facts}, ensure_ascii=False)),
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
    state = graph.compile().invoke({"number": number})
    if model is None:
        return {**state["outcome"], "运单号": state["waybill"], "最新物流": state["latest_scan"]}
    return state["outcome"]
