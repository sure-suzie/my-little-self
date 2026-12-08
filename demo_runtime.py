"""MVP Demo B2 configuration, scoped to the existing room UI and one session."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import streamlit as st

import agent
import model
import onboarding
from storage import Store


ROOT = Path(__file__).resolve().parent
DEMO_PROMPT_PATH = ROOT / "demo_persona.md"
DEMO_PERSONA = DEMO_PROMPT_PATH.read_text(encoding="utf-8")
VERSION = "mvp-1.0-b2-candidate"
DEMO_PROFILE = {
    "name": "小时候的我",
    "interests": "用废纸剪公交站牌，给玩具公交车排站",
    "habits": "别人插队时会直说。喜欢从头按顺序数一遍，先看眼前的小细节。",
}
QUIET_STYLE = "留意眼前的小细节；对自己有把握的看法可以直说。"
REFERENCE_PREFIX = "以下 JSON 为本轮参考资料。\n"
OPEN_PREFERENCE = re.compile(
    r"(?:你|小小的你)(?:平时|平常|小时候|自己|一般|最|都|比较|更|还)*"
    r"(?:喜欢(?:玩|做)?什么|爱(?:玩|做)?什么|有什么(?:爱好|兴趣))"
    r"(?:游戏|活动|东西|事|吗)?[？?。！!]*$"
)
NO_TOPIC = re.compile(r"(?:先不|不要|别|不用|不想)(?:提|聊|谈|说|扯)(?:到|起)?")
FICTION = re.compile(r"完全虚构|来编|接着编|当作想象|角色扮演|假装|一起想象")
GUESS = re.compile(r"当猜想|猜一个|猜一猜|只是猜|猜测|说不定")
UNCONFIRMED_USER = re.compile(r"我会不会|我(?:也|有点|不太)?(?:不确定|记不清)|我只是猜")
SOURCE_FOLLOWUP = re.compile(r"哪件事.{0,8}确认|那段.{0,10}发生过|之前.{0,8}确认")


@dataclass(frozen=True)
class Topic:
    label: str
    anchors: tuple[str, ...]
    actions: tuple[str, ...]
    direct_mentions: tuple[str, ...] = ()


INTEREST = Topic(
    DEMO_PROFILE["interests"],
    ("公交站牌", "站牌", "玩具公交车", "玩具巴士", "小巴士"),
    ("剪", "设计", "画", "做", "排站", "玩", "摆", "涂色", "喜欢", "怎么"),
    ("给小车排站", "给玩具车排站"),
)
COUNTING = Topic(
    "喜欢从头按顺序数一遍", ("数数", "点数", "计数", "挨个数"),
    ("喜欢", "怎么", "漏了", "从头"), ("从头数一遍", "按顺序数"),
)
QUEUE = Topic(
    "别人插队时会直说", ("插队",), ("怎么办", "怎么做", "告诉", "排队", "生气", "说", "有人"),
)
SOURCE_RULES = (
    "历史序号从此参考资料之后的第一条历史消息起算，序号只表示来源。",
    "只有 A 中明确确认的具体动作、时间、频率与感受可以当童年事实复述。B 只供此刻喜好与反应。",
    "C 延续为故事；D 和用户自己说不确定的内容保留未知。问到真假时说明来源，别把上轮自己的话当证实。",
    "对方刚说的眼前事实可以接住。没有 A 支持时，别为了回答而给自己添做过的事或习惯。",
    "回复就用孩子日常的话。对方没问记忆来源时，不必解释分类；可以只说自己的观察、喜好、不同意见或不懂。",
)


def load_config():
    return model.load_config(ROOT / ".streamlit" / "secrets.toml", environ={})


def database_path():
    # Hold the directory handle in Streamlit session state for reruns only.
    if "_demo_database" not in st.session_state:
        directory = TemporaryDirectory(prefix="childhood-demo-")
        path = Path(directory.name) / "session.sqlite3"
        Store(path).save_profile(**DEMO_PROFILE)
        st.session_state["_demo_database"] = directory
    return Path(st.session_state["_demo_database"].name) / "session.sqlite3"


def retrieve_memories(store, question):
    selected = store.context(question)
    if not selected:
        return []
    # The existing selector returns a narrow projection. Recover each full row
    # before classifying confirmed facts.
    by_id = {record["id"]: record for record in store.memories()}
    return [by_id[row["id"]] for row in selected if row["id"] in by_id]


def relevant(topic, question):
    if NO_TOPIC.search(question):
        return False
    if any(phrase in question for phrase in topic.direct_mentions):
        return True
    clauses = re.split(r"[，。！？；、,.!?;]", question)
    return any(
        any(anchor in clause for anchor in topic.anchors)
        and any(action in clause for action in topic.actions)
        for clause in clauses
    )


def history_sources(history):
    origins = {"C": [], "D": [], "unconfirmed_user": []}
    current_frame = None
    for index, message in enumerate(history, 1):
        content = message["content"]
        if message["role"] == "user":
            current_frame = "C" if FICTION.search(content) else "D" if GUESS.search(content) else None
            if current_frame == "C":
                origins["C"].append(index)
            if UNCONFIRMED_USER.search(content):
                origins["unconfirmed_user"].append(index)
        else:
            origins[current_frame or "D"].append(index)
    return origins


def approved_childhood(record):
    return (record.get("kind") == "childhood" and record.get("source") == "user_reported"
            and record.get("status") == "confirmed" and not record.get("sensitive"))


def build_messages(profile, records, history, question, *, onboarding_profile=None):
    messages = agent.build_messages({}, [], history, question)
    recent = messages[2:-1]
    origins = history_sources(recent)
    interest = profile.get("interests", "").strip()
    habits = profile.get("habits", "")
    preferences = {}
    if habits == DEMO_PROFILE["habits"]:
        preferences["表达倾向"] = QUIET_STYLE
    open_preference = not NO_TOPIC.search(question) and OPEN_PREFERENCE.search(question.strip())
    if interest and (open_preference or (interest == INTEREST.label and relevant(INTEREST, question))):
        preferences["本轮相关兴趣"] = interest
    behaviors = [topic.label for topic in (COUNTING, QUEUE)
                 if topic.label in habits and relevant(topic, question)]
    if behaviors:
        preferences["本轮相关行为倾向"] = behaviors
    confirmed = dict.fromkeys(record["text"][:450] for record in records if approved_childhood(record))
    context = {
        "角色称呼": profile.get("name") or "小小的我",
        "A 用户确认的真实童年经历": [
            {"内容": text, "来源": "用户确认", "状态": "confirmed"} for text in confirmed
        ],
        "B 用户确认的兴趣偏好性格": preferences,
        "C 本会话的故事和想象": {"历史序号": origins["C"]},
        "D 模型推测或未证实的助手历史": {"历史序号": origins["D"]},
        "用户尚未确认的陈述": {"历史序号": origins["unconfirmed_user"]},
        "资料使用边界": SOURCE_RULES,
    }
    if onboarding_profile is not None:
        personal = {
            "性格关键词": onboarding_profile.temperament,
            "希望保留的特点": onboarding_profile.keep,
            "对话偏好": onboarding_profile.relationship,
        }
        if not NO_TOPIC.search(question):
            interests = (onboarding_profile.interests if open_preference
                         else onboarding.relevant_interests(onboarding_profile, question))
            if interests:
                personal["本轮相关兴趣"] = interests
        context["B 用户确认的兴趣偏好性格"] = personal
        context["A 用户确认的真实童年经历"] = ([
            {"内容": onboarding_profile.memory, "来源": "问卷中由用户明确确认", "状态": "confirmed"},
        ] if onboarding_profile.memory else [])
        context["用户希望留到自己提起的话题"] = onboarding_profile.boundaries
        context["资料使用边界"] = (*SOURCE_RULES,
            "个性化档案仅用于理解用户填写的资料。在用户主动提到某话题之前，不引出用户设定的话题边界。",
            "A 为空时没有已确认的童年事件。被问起具体往事时直接承认没有确认的信息。"
            "不要把兴趣、习惯、想象或猜测写成发生过的事，也不要猜当时发生过多少次。",
            "有 A 时只复述其中确认的情节。不要把现在的性格套到当年的场景，或补出当时的样子、动作、感受。"
            "若确实想分享新的画面，用‘我想象……’之类的词把它标成想象。",
        )
    messages[0] = {"role": "system", "content": DEMO_PERSONA}
    messages[1] = {"role": "user", "content": REFERENCE_PREFIX + json.dumps(context, ensure_ascii=False)}
    return messages


def reply_turn(question, profile, history, retrieve, *, config=None, onboarding_profile=None):
    question = question.strip()
    if not question:
        return None
    urgent = agent.safety_reply(question)
    if urgent:
        return agent.TurnReply(question, urgent, "现实安全")
    records = retrieve(question)
    if config is None:
        return agent.TurnReply(question, agent.demo_reply(profile, records, question), "模拟回复")
    if SOURCE_FOLLOWUP.search(question):
        for previous in history[-12:]:
            if previous["role"] == "user":
                records.extend(retrieve(previous["content"]))
    messages = build_messages(profile, records, history, question, onboarding_profile=onboarding_profile)
    answer = model.chat(messages, config)
    return agent.TurnReply(question, answer, "真实模型")
