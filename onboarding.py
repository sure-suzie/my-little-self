"""Session-only childhood profile, assembled from explicit user answers."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Question:
    key: str
    title: str
    hint: str
    placeholder: str
    choices: tuple[str, ...] = ()
    optional: bool = False


QUESTIONS = (
    Question("temperament", "小时候的你是什么性格？",
             "选几个像你的词，也可以用自己的话补充。", "例如：熟起来以后就话很多",
             ("好奇", "安静", "活泼", "慢热", "调皮", "爱想象", "认真", "容易害羞")),
    Question("interests", "小时候最喜欢做什么？",
             "想想有空时最想做的事，可以多选，也可以自定义。", "例如：用纸盒搭小房子",
             ("画画", "折纸", "搭积木", "踢球", "看故事书", "听音乐", "玩拼图", "观察小动物", "骑车")),
    Question("memory", "有没有印象深刻的童年经历？",
             "一件普通但记得的小事就可以，也可以留空。", "例如：我和朋友用旧纸盒做过一辆小火车",
             optional=True),
    Question("keep", "你希望小时候的自己保留哪些性格特点？",
             "用一句话留住你想再见到的那一面。", "例如：会为一件小事高兴很久"),
    Question("relationship", "你希望它如何与你相处？",
             "选一种你喜欢的相处方式，也可以选几种。", "例如：想不明白时就说不知道",
             ("轻松聊天", "一起创造故事", "倾听和回应", "偶尔分享不同的想法")),
    Question("boundaries", "有什么话题不希望它主动提及？",
             "写下想留到自己开口的话题。也可以留空。", "例如：考试排名",
             optional=True),
)

AGE = "7–9 岁"
INTEREST_ALIASES = {
    "画画": ("绘画", "涂鸦", "水彩", "彩铅", "素描", "画笔"),
    "折纸": ("纸飞机", "纸船", "千纸鹤", "折纸鹤"),
    "搭积木": ("积木", "乐高"),
    "踢球": ("足球", "球门"),
    "看故事书": ("童话书", "绘本"),
    "听音乐": ("听歌", "唱歌"),
    "玩拼图": ("拼图",),
    "观察小动物": ("小动物", "看蚂蚁"),
    "骑车": ("自行车", "骑单车"),
}
TERM_SEPARATOR = re.compile(r"[，,、；;\n]")


@dataclass(frozen=True)
class Profile:
    temperament: tuple[str, ...]
    interests: tuple[str, ...]
    memory: str
    keep: str
    relationship: tuple[str, ...]
    boundaries: str


def empty_draft():
    return {question.key: {"choices": [], "text": ""} for question in QUESTIONS}


def terms(answer):
    extras = TERM_SEPARATOR.split(answer["text"])
    return tuple(dict.fromkeys(value.strip() for value in [*answer["choices"], *extras] if value.strip()))


def answered(draft, question):
    item = draft[question.key]
    return bool(terms(item) if question.choices else item["text"].strip())


def is_complete(draft):
    return all(question.optional or answered(draft, question) for question in QUESTIONS)


def confirm(draft, *, memory_confirmed):
    if not is_complete(draft):
        raise ValueError("请先完成必答问题。")
    return Profile(
        temperament=terms(draft["temperament"]),
        interests=terms(draft["interests"]),
        memory=draft["memory"]["text"].strip() if memory_confirmed else "",
        keep=draft["keep"]["text"].strip(),
        relationship=terms(draft["relationship"]),
        boundaries=draft["boundaries"]["text"].strip(),
    )


def relevant_interests(profile, question):
    matches = []
    for interest in profile.interests:
        direct = (interest, *INTEREST_ALIASES.get(interest, ()))
        if any(len(term) >= 2 and term in question for term in direct):
            matches.append(interest)
    return matches


def summary(profile):
    return (
        ("角色年龄", AGE),
        ("性格关键词", "、".join(profile.temperament)),
        ("兴趣爱好", "、".join(profile.interests)),
        ("已确认的童年记忆", profile.memory or "暂无已确认经历"),
        ("希望保留的特点", profile.keep),
        ("对话偏好", "、".join(profile.relationship)),
        ("话题边界", profile.boundaries or "未填写"),
    )
