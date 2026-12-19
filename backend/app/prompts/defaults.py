from dataclasses import dataclass


@dataclass(frozen=True)
class PromptScene:
    label: str
    default_content: str
    preview_role: str


SCENES = {
    "buyer_logistics_reply": PromptScene(
        label="买家物流答复",
        default_content="用简洁中文回答。先说明目前已核实的事实，再给出买家可以执行的下一步。",
        preview_role="为买家写一段物流答复。",
    ),
    "support_supervisor_plan": PromptScene(
        label="客服主管调查规划",
        default_content="优先核对物流，再核对签收及反馈。涉及处理规范时检索内部规则，证据齐备后汇总报告。",
        preview_role="根据样例规划下一步，只输出包含 next_agent、task、reason 的 JSON。",
    ),
    "support_ticket_draft": PromptScene(
        label="客服工单回复草稿",
        default_content="先用简短称呼回应买家，再说明核实结果、缺失证据和下一步。语气平实，便于客服复核。",
        preview_role="为客服生成一份待人工复核的工单回复草稿。",
    ),
}
