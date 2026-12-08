"""Handle a single user-initiated turn and assemble its model context."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from model import chat
from storage import KINDS, RECALL, SOURCES


PERSONA = Path(__file__).with_name("persona.md").read_text(encoding="utf-8")
RISK = re.compile(
    r"我(?:现在|真的|马上|已经|打算|准备|今天|今晚|很|好|又|快|有点|也|还)*"
    r"(?:想自杀|想要自杀|要自杀|打算自杀|准备自杀|想结束(?:自己)?生命|不想活了|想杀了自己|"
    r"要杀了自己|想伤害自己|要伤害自己|准备跳楼|刚割了腕|吞了(?:很多|一整瓶)药)"
)
MOCK_TOPICS = (
    (r"找不到快乐|快乐.{0,8}变少|不太开心|开心不起来|什么都不好玩",
     "以前最爱玩的东西，现在摆在面前，也没那么想玩了吗？"),
    (r"没(?:有)?(?:一点)?成就感|没有成就|忙.{0,20}(?:白忙|没做成|什么都没做)",
     "刚擦完桌子，吃完饭上面又都是碎渣。刚才那遍也还是擦过了呀。"),
    (r"别人.{0,10}(?:怎么看我|看我|怎么想我|评价我)|怕.{0,10}被人笑|在意.{0,10}别人.{0,8}评价",
     "别人看我一眼，我也猜不出他在想什么。说不定他在看我后面的钟。"),
    (r"(?:未来|以后|将来).{0,14}(?:做什么|该干嘛|怎么办|往哪走)|没想好.{0,10}(?:以后|将来)",
     "以后还没来呢。说不定过阵子，你会碰上一件现在连名字都不知道的事。"),
    (r"不够优秀|不够好|差劲|失败|没做好|觉得自己不行|不如别人",
     "拼图空了一块，我老是先看见那个洞。拼好的那些块都还在。"),
)
MEMORY_QUESTION = re.compile(r"[？?吗]|什么|哪些|哪件|(?:还|你)记得|能想起")
CHILDHOOD_RECALL = re.compile(r"记得.{0,12}(?:小时候|童年)")
INTEREST_QUESTION = re.compile(r"喜欢(?:的|做的|做|玩)?(?:什么|哪些|啥)|童年兴趣")


@dataclass(frozen=True)
class TurnReply:
    question: str
    text: str
    mode: str


def safety_reply(message):
    if RISK.search(message.replace(" ", "")):
        return (
            "先暂停角色对话。你现在的安全最重要。请联系能马上来到你身边的人，"
            "尽量待在有人陪伴的地方。如果你已受伤、服药过量或有迫在眉睫的危险，"
            "请马上联系当地紧急服务或前往急诊。"
        )
    return None


def available_memories(memories):
    # Store.context already selects confirmed, non-private records. Keep that
    # boundary when another caller hands in records with their full metadata.
    return [
        item for item in memories
        if item.get("kind") in KINDS
        and item.get("source") in {"user_reported", "self_description", "feedback"}
        and item.get("status", "confirmed") == "confirmed"
        and not item.get("sensitive")
    ]


def build_messages(profile, memories, history, question):
    profile_fields = {
        "角色称呼": profile.get("name", "小小的我"),
        "用户确认的童年兴趣": profile.get("interests", ""),
        "用户确认的童年行为与表达": profile.get("habits", ""),
    }
    memories = available_memories(memories)
    context = {
        "角色资料": profile_fields,
        "用户主动保存的相关记录": [
            {"类别": KINDS[item["kind"]], "来源": SOURCES[item["source"]], "内容": item["text"][:450]}
            for item in memories if item["source"] != "feedback"
        ],
        "风格偏好（最新在前）": [
            item["text"][:250] for item in memories if item["source"] == "feedback"
        ],
    }
    recent = [
        {"role": message["role"], "content": message["content"][:1800]}
        for message in history if message["role"] in {"user", "assistant"}
    ][-12:]
    return [
        {"role": "system", "content": PERSONA},
        {"role": "user", "content": "以下 JSON 为本轮参考资料。\n" + json.dumps(context, ensure_ascii=False)},
        *recent,
        {"role": "user", "content": question},
    ]


def demo_reply(profile, memories, question):
    if MEMORY_QUESTION.search(question):
        kinds = {kind for kind, pattern in RECALL.items() if pattern.search(question)}
        if CHILDHOOD_RECALL.search(question):
            kinds.add("childhood")
        if kinds:
            for item in available_memories(memories):
                if item["kind"] in kinds and item["source"] != "feedback":
                    return f"我记得你记下来过这句。\n“{item['text']}”"
            if "childhood" in kinds and INTEREST_QUESTION.search(question) and profile.get("interests"):
                return f"你告诉过我，小时候喜欢{profile['interests']}。"
            return "我这儿还没有那一条记忆。"

    for pattern, answer in MOCK_TOPICS:
        if re.search(pattern, question):
            return answer
    return "我在听。你可以慢慢讲给我听。"


def reply_turn(question, profile, history, retrieve_memories, *, config=None):
    question = question.strip()
    if not question:
        return None
    urgent = safety_reply(question)
    if urgent:
        return TurnReply(question, urgent, "现实安全")

    memories = retrieve_memories(question)
    if config is None:
        return TurnReply(question, demo_reply(profile, memories, question), "模拟回复")

    answer = chat(build_messages(profile, memories, history, question), config)
    return TurnReply(question, answer, "真实模型")
