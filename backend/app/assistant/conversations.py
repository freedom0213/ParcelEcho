# 管理买家 AI 会话和问答历史，通过 SSE 将生成过程推送给前端。

import json
import logging
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from queue import Empty, Queue
from threading import Thread

from fastapi import HTTPException
from sqlalchemy import case, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import Account
from app.auth.service import require_role
from app.orders.service import order_detail
from app.orders.models import Order
from app.tickets.models import TicketCase
from .models import BuyerConversation, BuyerExchange
from .schemas import (
    ChatReply, ChatRequest, ChatTurn, ConversationDetail, ConversationMessage,
    ConversationSummary, ConversationUpdate, LookupOrder, QueryContext,
)
from .service import answer_question

logger = logging.getLogger(__name__)


# 生成带 UTC 时区的时间字符串，供会话和消息记录使用。
def now() -> str:
    return datetime.now(timezone.utc).isoformat()


# 校验买家身份，只读取本人尚未删除的会话。
def owned_conversation(db: Session, user: Account, conversation_id: int) -> BuyerConversation:
    require_role(user, "buyer")
    conversation = db.scalar(select(BuyerConversation).where(
        BuyerConversation.id == conversation_id, BuyerConversation.buyer_id == user.id,
        BuyerConversation.deleted_at.is_(None),
    ))
    if conversation is None:
        raise HTTPException(404, "会话不存在或不可见")
    return conversation


# 按最近更新时间列出当前买家尚未删除的会话。
def list_conversations(db: Session, user: Account):
    require_role(user, "buyer")
    return db.scalars(select(BuyerConversation).where(
        BuyerConversation.buyer_id == user.id,
        BuyerConversation.deleted_at.is_(None),
    ).order_by(BuyerConversation.updated_at.desc(), BuyerConversation.id.desc())).all()


# 创建买家会话；如指定了订单，先确认买家有权查看它。
def start_conversation(db: Session, user: Account, number: str | None):
    require_role(user, "buyer")
    if number:
        order_detail(db, user, number)
    conversation = BuyerConversation(buyer_id=user.id, order_number=number or None,
                                     title="新会话", updated_at=now())
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


# 按会话版本顺序取出所有已保存的问答。
def exchange_rows(db: Session, conversation_id: int):
    return db.scalars(select(BuyerExchange).where(
        BuyerExchange.conversation_id == conversation_id,
    ).order_by(BuyerExchange.revision)).all()


# 兼容旧版回复：缺少查询上下文时，用旧订单绑定和查件结果补齐。
def legacy_reply(reply: dict, bound: Order | None) -> ChatReply:
    parsed = ChatReply.model_validate(reply)
    if parsed.query_context is None:
        targets = {item.number: LookupOrder(number=item.number, product=item.product) for item in parsed.parcels}
        for item in parsed.signatures:
            targets.setdefault(item.order_number, LookupOrder(number=item.order_number, product=""))
        parsed.query_context = QueryContext(
            default_order=LookupOrder(number=bound.number, product=bound.product) if bound else None,
            queried_orders=list(targets.values()),
        )
    return parsed


# 更新标题或订单绑定；换绑前补齐历史回复的旧订单上下文。
def update_conversation(db: Session, user: Account, conversation_id: int, data: ConversationUpdate):
    db.execute(text("BEGIN IMMEDIATE"))
    conversation = owned_conversation(db, user, conversation_id)
    if data.title is not None:
        conversation.title = data.title
        conversation.updated_at = now()
    if "order_number" in data.model_fields_set:
        number = data.order_number or None
        if number:
            order_detail(db, user, number)
        if number != conversation.order_number:
            bound = db.get(Order, conversation.order_number) if conversation.order_number else None
            for row in exchange_rows(db, conversation.id):
                if not row.reply.get("query_context"):
                    row.reply = legacy_reply(row.reply, bound).model_dump(mode="json")
            conversation.order_number = number
            conversation.updated_at = now()
    db.commit()
    return conversation


# 将自己的会话标记为已删除，而不是物理删除问答记录。
def delete_conversation(db: Session, user: Account, conversation_id: int) -> None:
    conversation = owned_conversation(db, user, conversation_id)
    conversation.deleted_at = now()
    db.commit()


# 组装会话详情、历史问答及各调查已创建的工单编号。
def conversation_detail(db: Session, user: Account, conversation_id: int):
    conversation = owned_conversation(db, user, conversation_id)
    exchanges = exchange_rows(db, conversation_id)
    bound = db.get(Order, conversation.order_number) if conversation.order_number else None
    handoffs = [item.reply["investigation_id"] for item in exchanges if item.reply.get("handoff_order")]
    tickets = db.execute(select(TicketCase.investigation_id, TicketCase.ticket_id).where(
        TicketCase.investigation_id.in_(handoffs),
    )).all() if handoffs else []
    return ConversationDetail(**ConversationSummary.model_validate(conversation).model_dump(),
                              exchanges=[{"question": row.question, "reply": legacy_reply(row.reply, bound)}
                                         for row in exchanges], ticket_ids=dict(tickets))


# 校验会话版本，带上最近四轮问答发起生成，并返回 SSE 事件迭代器。
def stream_message(sessions: sessionmaker, user: Account, conversation_id: int,
                   data: ConversationMessage) -> Iterator[str]:
    with sessions() as db:
        conversation = owned_conversation(db, user, conversation_id)
        if conversation.revision != data.revision:
            raise HTTPException(409, "会话已在另一窗口更新，请重试")
        number = conversation.order_number
        previous = db.scalars(select(BuyerExchange).where(
            BuyerExchange.conversation_id == conversation_id,
        ).order_by(BuyerExchange.revision.desc()).limit(4)).all()
        history = [turn for exchange in reversed(previous) for turn in (
            ChatTurn(role="user", content=exchange.question),
            ChatTurn(role="assistant", content=exchange.reply["answer"][:3000]),
        )]
    queue: Queue[dict | None] = Queue()

    # 在线程中执行问答并保存结果，再向队列发送完成或错误事件。
    def run():
        try:
            reply = answer_question(sessions, user, ChatRequest(message=data.message, history=history),
                                    number, emit=queue.put)
            title = save_exchange(sessions, user.id, conversation_id, data, reply)
            queue.put({"type": "done", "reply": reply.model_dump(mode="json"), "revision": data.revision + 1, "title": title})
        except HTTPException as error:
            queue.put({"type": "error", "message": error.detail})
        except Exception:
            logger.exception("buyer_conversation_failed id=%d", conversation_id)
            queue.put({"type": "error", "message": "暂时无法保存回复，请稍后重试"})
        finally:
            queue.put(None)

    # 启动生成线程，从队列逐条发出 SSE 事件，空闲时发送心跳。
    def events():
        Thread(target=run, daemon=True, name="buyer-reply").start()
        while True:
            try:
                event = queue.get(timeout=10)
            except Empty:
                yield ": keepalive\n\n"
                continue
            if event is None:
                return
            yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"

    return events()


# 从首条问题中去掉常见寒暄，截取简短摘要作为会话标题。
def make_title(message: str) -> str:
    text = " ".join(message.split())
    opening = re.sub(r"^(?:你好[，,、 ]*|请问[，,、 ]*|请帮我|帮我|麻烦帮我|我想知道)+", "", text)
    summary = re.split(r"[。！？!?；;]", opening, maxsplit=1)[0].strip(" ，,") or text
    return summary if len(summary) <= 28 else summary[:27].rstrip() + "…"


# 同一事务内检查版本并保存问答；首轮可自动设置会话标题。
def save_exchange(sessions, buyer_id: int, conversation_id: int,
                  data: ConversationMessage, reply: ChatReply) -> str:
    """The revision check and completed exchange commit atomically."""
    with sessions.begin() as db:
        values = {"updated_at": now(), "revision": data.revision + 1}
        if data.revision == 0:
            values["title"] = case((BuyerConversation.title == "新会话", make_title(data.message)), else_=BuyerConversation.title)
        result = db.execute(update(BuyerConversation).where(
            BuyerConversation.id == conversation_id, BuyerConversation.buyer_id == buyer_id,
            BuyerConversation.revision == data.revision,
            BuyerConversation.deleted_at.is_(None),
        ).values(**values))
        if result.rowcount != 1:
            raise HTTPException(409, "会话已在另一窗口更新，请重试")
        db.add(BuyerExchange(conversation_id=conversation_id, revision=data.revision + 1,
                             question=data.message, reply=reply.model_dump(mode="json")))
        return db.scalar(select(BuyerConversation.title).where(BuyerConversation.id == conversation_id))
