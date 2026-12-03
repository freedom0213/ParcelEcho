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
    "support_ticket_draft": PromptScene(
        label="客服工单回复草稿",
        default_content="先用简短称呼回应买家，再说明核实结果、缺失证据和下一步。语气平实，便于客服复核。",
        preview_role="为客服生成一份待人工复核的工单回复草稿。",
    ),
}
