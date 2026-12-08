"""Standalone Streamlit product demo for the frozen childhood-self character."""
from base64 import b64encode
from html import escape
from pathlib import Path

import streamlit as st
from streamlit.components import v1 as components

import demo_runtime
import onboarding
from model import ModelError


ASSETS = Path(__file__).with_name("assets")
CHARACTER = ASSETS / "demo-character.png"
AVATAR = ASSETS / "demo-character-avatar.png"
ROOM = ASSETS / "isometric-room.webp"
DEFAULT_ROLE_NAME = "小时候的你"
NAME_PROMPT = "你想怎么称呼小时候的自己？"
USER_NAME = "成年的你"

st.set_page_config(page_title="童年自我 Agent", page_icon="🪁", layout="wide")
st.html(f"<style>{(ASSETS / 'demo.css').read_text(encoding='utf-8')}</style>")
state = st.session_state
state.setdefault("demo_stage", "welcome")
state.setdefault("onboarding_step", 0)
state.setdefault("onboarding_generation", 0)
state.setdefault("onboarding_draft", onboarding.empty_draft())
state.setdefault("onboarding_profile", None)
state.setdefault("onboarding_error", None)
state.setdefault("demo_role_name", DEFAULT_ROLE_NAME if state.onboarding_profile is not None else None)
state.setdefault("demo_editing_name", False)
state.setdefault("demo_transcript", [])
state.setdefault("demo_history", [])
state.setdefault("demo_pending", None)
state.setdefault("demo_failure", None)


def begin_onboarding():
    state.onboarding_step = 0
    state.onboarding_error = None
    state.demo_stage = "questions"


def open_name_step():
    state.onboarding_error = None
    state.demo_stage = "name"


def open_chat():
    if state.onboarding_profile is not None:
        state.demo_stage = "chat"


def go_home():
    state.demo_stage = "welcome"


def restart_chat():
    state.demo_transcript = []
    state.demo_history = []
    state.demo_pending = None
    state.demo_failure = None


def recreate_profile():
    restart_chat()
    state.onboarding_generation += 1
    state.onboarding_draft = onboarding.empty_draft()
    state.onboarding_profile = None
    state.demo_role_name = None
    state.demo_editing_name = False
    open_name_step()


def enqueue(question):
    question = question.strip()
    if question and state.demo_pending is None:
        state.demo_pending = question
        state.demo_failure = None


def submit():
    enqueue(state.get("demo_message") or "")


def retry():
    enqueue(state.demo_failure["question"])


def art_uri(path):
    return f"data:image/{path.suffix[1:]};base64," + b64encode(path.read_bytes()).decode("ascii")


def role_name():
    return state.demo_role_name or DEFAULT_ROLE_NAME


def artwork(*, caption=True):
    current_name = role_name()
    name = escape(current_name)
    room_name = "小时候的房间" if current_name == DEFAULT_ROLE_NAME else f"{name}的房间"
    label = f'<figcaption><span aria-hidden="true"></span>{room_name}</figcaption>' if caption else ""
    portrait = f'<img class="demo-room-child" src="{art_uri(CHARACTER)}" alt="{name}，戴着粉色发带的像素人物" />'
    if not caption:
        portrait = f"""
          <button type="button" class="demo-room-actor" aria-label="让{name}在地毯上走两步">
            {portrait}<span class="demo-room-name">{name}</span>
          </button>
          <button type="button" class="demo-room-archive" aria-label="打开角色档案" title="打开角色档案">
            <img src="{art_uri(ASSETS / 'welcome-star-jar.png')}" alt="" />
          </button>
        """
    st.html(f"""
        <figure class="demo-art">
          <div class="demo-artwork">
            <img class="demo-room-image" src="{art_uri(ROOM)}"
                 alt="杏粉色的像素房间，窗外有夕光和楼房，屋里摆着书桌、小床和玩具熊" />
            {portrait}
          </div>
          {label}
        </figure>
    """)


def header():
    with st.container(key="demo_header"):
        brand, back = st.columns([4, 1], vertical_alignment="center")
        with brand:
            st.html(f"""
              <div class="demo-brand">
                <span class="demo-brand-icon"><img src="{art_uri(AVATAR)}" alt="" /></span>
                <span>童年自我 <small>Agent</small></span>
              </div>
            """)
        if state.demo_stage != "welcome":
            with back:
                st.button("返回房间" if state.demo_stage == "chat" else "返回欢迎页",
                          on_click=go_home, key="demo_back",
                          disabled=state.demo_pending is not None)


def welcome():
    font = b64encode((ASSETS / "welcome-pixel.woff2").read_bytes()).decode("ascii")
    styles = (ASSETS / "welcome.css").read_text(encoding="utf-8")
    with st.container(key="demo_welcome"):
        st.html(f"""
          <style>
          [data-testid="stAppViewContainer"]:has(.st-key-demo_welcome) {{
            --welcome-city: url("{art_uri(ASSETS / 'welcome-night-city.png')}");
            --welcome-cloud: url("{art_uri(ASSETS / 'welcome-night-cloud.png')}");
            --welcome-moon: url("{art_uri(ASSETS / 'welcome-night-moon.png')}");
          }}
          @font-face {{
            font-family: "Welcome Pixel";
            src: url("data:font/woff2;base64,{font}") format("woff2");
            font-display: swap;
          }}
          {styles}
          </style>
          <div class="demo-intro">
            <h1>和小时候的自己，<br><em>说说话。</em></h1>
            <p>如果有机会重新遇见小时候的自己，你们会聊些什么？</p>
          </div>
        """)
        st.html(f"""
          <figure class="demo-star-jar">
            <img src="{art_uri(ASSETS / 'welcome-star-jar.png')}" alt="装满彩色折纸星星的透明像素玻璃瓶">
            <span class="demo-jar-cork" aria-hidden="true"></span>
            <div class="demo-jar-glints" aria-hidden="true"><span></span><span></span><span></span></div>
            <div class="demo-jar-flight" aria-hidden="true">
              <span></span><span></span><span></span><span></span><span></span><span></span>
            </div>
          </figure>
        """)
        st.button("开始认识小时候的自己", type="primary", on_click=open_name_step, key="demo_start")
        if state.onboarding_profile is not None:
            st.button("继续对话", on_click=open_chat, key="demo_resume")
        components.html((ASSETS / "welcome-motion.html").read_text(encoding="utf-8"), height=0)


def show_profile(profile):
    entries = "".join(
        f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>"
        for label, value in onboarding.summary(profile)
    )
    st.html(f'<div class="demo-profile"><dl>{entries}</dl></div>')


def move_question(action, question, choices_key, text_key):
    draft = state.onboarding_draft
    draft[question.key] = {
        "choices": [] if action == "skip" else state.get(choices_key, []),
        "text": "" if action == "skip" else (state.get(text_key) or "").strip(),
    }
    state.onboarding_error = None
    if action == "back":
        if state.onboarding_step == 0:
            open_name_step()
        else:
            state.onboarding_step -= 1
    elif not question.optional and not onboarding.answered(draft, question):
        state.onboarding_error = ("先选一个选项，或写一点你的想法，再继续。"
                                  if question.choices else "写一句你的想法，再继续。")
    elif state.onboarding_step == len(onboarding.QUESTIONS) - 1:
        state.demo_stage = "review"
    else:
        state.onboarding_step += 1


def archive_font_face():
    font = b64encode((ASSETS / "questionnaire-pixel.woff2").read_bytes()).decode("ascii")
    return f"""
          @font-face {{
            font-family: "Archive Pixel";
            src: url("data:font/woff2;base64,{font}") format("woff2");
            font-display: swap;
          }}
    """


def archive_styles():
    styles = (ASSETS / "questionnaire.css").read_text(encoding="utf-8")
    st.html(f"""
          <style>
          {archive_font_face()}
          [data-testid="stAppViewContainer"]:has(.st-key-demo_archive_setup) {{
            --question-cloud: url("{art_uri(ASSETS / 'welcome-night-cloud.png')}");
            --question-star: url("{art_uri(ASSETS / 'questionnaire-star.png')}");
            --question-icons: url("{art_uri(ASSETS / 'questionnaire-icons.png')}");
          }}
          {styles}
          </style>
    """)


def archive_heading(title, hint, kind, *, nickname=None):
    label = f' <span class="archive-nickname">{escape(nickname)}</span>' if nickname is not None else ""
    st.html(f'<div class="archive-heading" data-question="{escape(kind)}">'
            f'<h1 class="demo-onboarding-title">{escape(title)}{label}</h1>'
            f'<p class="demo-onboarding-hint">{escape(hint)}</p></div>')


def render_questions():
    step = state.onboarding_step
    total = len(onboarding.QUESTIONS)
    question = onboarding.QUESTIONS[step]
    answer = state.onboarding_draft[question.key]
    suffix = f"{state.onboarding_generation}_{step}"
    choices_key, text_key = f"demo_choices_{suffix}", f"demo_answer_{suffix}"
    args = (question, choices_key, text_key)
    stars = "".join(
        f'<span data-status="{("done" if index < step else "current" if index == step else "upcoming")}"></span>'
        for index in range(total)
    )
    with st.container(key="demo_archive_setup"):
        archive_styles()
        st.html(f"""
          <div class="questionnaire-progress">
            <span class="questionnaire-stars" aria-hidden="true">{stars}</span>
            <span>第 {step + 1} 题，共 {total} 题</span>
          </div>
        """)
        with st.container(key=f"demo_archive_card_{suffix}"):
            archive_heading(question.title, question.hint, question.key)
            with st.form(f"demo_question_{suffix}", border=False, enter_to_submit=False):
                if question.choices:
                    st.pills("可以多选", question.choices, selection_mode="multi",
                             default=answer["choices"], key=choices_key)
                st.text_area("补充（选填）" if question.choices else "你的回答", value=answer["text"],
                             placeholder=question.placeholder, max_chars=800 if question.key == "memory" else 300,
                             key=text_key)
                back, other, onward = st.columns([1, 1, 1], gap="small")
                with back:
                    st.form_submit_button("上一步", on_click=move_question, args=("back", *args))
                with other:
                    if question.optional:
                        st.form_submit_button("跳过", on_click=move_question, args=("skip", *args))
                with onward:
                    st.form_submit_button("完成" if step == total - 1 else "下一步", type="primary",
                                          on_click=move_question, args=("next", *args))
            if state.onboarding_error:
                st.warning(state.onboarding_error)


def save_role_name(input_key, *, initial):
    state.demo_role_name = (state.get(input_key) or "").strip() or DEFAULT_ROLE_NAME
    state.demo_editing_name = False
    if initial:
        begin_onboarding()


def name_form(*, initial=False):
    key = "demo_initial_name" if initial else "demo_rename"
    input_key = f"{key}_input"
    with st.container(key="demo_role_name_form"):
        with st.form(key, border=False, enter_to_submit=False):
            st.text_input(NAME_PROMPT if initial else "角色名称", value=role_name(), key=input_key,
                          max_chars=24, label_visibility="collapsed" if initial else "visible")
            st.form_submit_button("确认名字" if initial else "保存名字", type="primary",
                                  on_click=save_role_name, args=(input_key,), kwargs={"initial": initial})


def render_name_step():
    with st.container(key="demo_archive_setup"):
        archive_styles()
        with st.container(key="demo_archive_card_name"):
            archive_heading(
                NAME_PROMPT,
                "这是你重新认识小时候的自己的第一步。取一个你喜欢的名字吧，以后也可以随时修改。",
                "name",
            )
            name_form(initial=True)

def save_profile(memory_key):
    profile = onboarding.confirm(state.onboarding_draft, memory_confirmed=bool(state.get(memory_key, False)))
    if profile != state.onboarding_profile:
        restart_chat()
    state.onboarding_profile = profile
    state.demo_stage = "chat"


def render_review():
    draft = state.onboarding_draft
    memory_text = draft["memory"]["text"].strip()
    memory_key = f"demo_confirm_memory_{state.onboarding_generation}"
    existing = state.onboarding_profile
    with st.container(key="demo_archive_setup"):
        archive_styles()
        with st.container(key="demo_archive_card_review"):
            archive_heading("我的童年人格卡", "看看卡片上的内容，确认后就能见到小时候的自己。",
                            "review", nickname=role_name())
            confirmed_memory = False
            if memory_text:
                st.text(memory_text)
                confirmed_memory = st.checkbox(
                    "我确认上面这段童年经历确实发生过", value=bool(existing and existing.memory == memory_text),
                    key=memory_key,
                    help="只有勾选确认，才会把这件事作为真实童年经历提供给角色。",
                )
            profile = onboarding.confirm(draft, memory_confirmed=confirmed_memory)
            show_profile(profile)
            st.caption("网页只在本次会话中保留资料。发送消息时，相关资料会随对话提供给模型服务。")
            back, ready = st.columns([1, 3], gap="small")
            with back:
                st.button("返回修改", on_click=begin_onboarding, key="demo_review_back")
            with ready:
                st.button("确认，去见小时候的自己", type="primary", key="demo_confirm_profile",
                          on_click=save_profile, args=(memory_key,))


def profile_panel():
    with st.container(key="demo_room_profile"), st.expander("角色档案"):
        show_profile(state.onboarding_profile)
        if state.demo_editing_name:
            name_form()
        else:
            st.button("修改名字", key="demo_open_name_editor",
                      disabled=state.demo_pending is not None,
                      on_click=lambda: state.update(demo_editing_name=True))
        st.button("修改人格资料", on_click=begin_onboarding, key="demo_edit_profile",
                  disabled=state.demo_pending is not None)
        st.button("重新创建童年人格", on_click=recreate_profile, key="demo_recreate_profile",
                  disabled=state.demo_pending is not None)


def bubble(role, content, *, safety=False):
    details = {"avatar": str(AVATAR)} if role == "assistant" else {}
    label = "安全提示" if safety else role_name() if role == "assistant" else USER_NAME
    with st.chat_message(role, **details):
        st.html(f'<p class="demo-message-name">{escape(label)}</p>')
        st.text(content)


def settings():
    try:
        config = demo_runtime.load_config()
    except ModelError as error:
        return None, str(error)
    if config is None:
        return None, "真实模型还未配置。请检查项目的 .streamlit/secrets.toml 后刷新页面。"
    return config, None


def complete_turn(config, question):
    try:
        # MVP keeps the B2 source separation and only uses the current conversation.
        # This product page never fetches or writes records in a memory database.
        reply = demo_runtime.reply_turn(
            question, {"name": role_name()}, state.demo_history, lambda _: [], config=config,
            onboarding_profile=state.onboarding_profile,
        )
        if reply is None or reply.mode not in ("真实模型", "现实安全"):
            raise ModelError("没有收到可显示的真实模型回复，请重试。")
    except ModelError as error:
        state.demo_failure = {"question": question, "message": str(error)}
    else:
        safety = reply.mode == "现实安全"
        state.demo_transcript.append((reply.question, reply.text, safety))
        if safety:
            state.demo_history = []
        else:
            state.demo_history = [
                *state.demo_history, {"role": "user", "content": reply.question},
                {"role": "assistant", "content": reply.text},
            ][-12:]
    state.demo_pending = None
    st.rerun()


def conversation():
    config, config_error = settings()
    pending = state.demo_pending
    failed = state.demo_failure
    name = escape(role_name())

    st.html('<h1 class="demo-section-title">聊天</h1>')
    with st.container(key="demo_conversation"):
        st.html(f"""
          <div class="demo-chat-heading">
            <span class="demo-chat-portrait"><img src="{art_uri(AVATAR)}" alt="" /></span>
            <strong>{name}</strong><span class="demo-chat-age">7–9 岁</span>
          </div>
        """)

        with st.container(height=350, key="demo_log", border=False):
            if not (state.demo_transcript or pending or failed):
                st.html(f"""
                  <div class="demo-empty">
                    <span class="demo-empty-portrait"><img src="{art_uri(AVATAR)}" alt="" /></span>
                    <p>今天想聊什么？</p>
                    <small>也可以先问问{name}喜欢玩什么。</small>
                  </div>
                """)
            for question, answer, safety in state.demo_transcript:
                bubble("user", question)
                bubble("assistant", answer, safety=safety)
            if pending or failed:
                bubble("user", pending or failed["question"])
            loading = st.empty() if pending and config is not None else None

        if config_error:
            st.error(config_error)
            if pending:
                state.demo_failure = {"question": pending, "message": config_error}
                state.demo_pending = None
                st.rerun()
        elif failed:
            st.error(failed["message"])
            st.button("重试发送", on_click=retry, key="demo_retry")
        profile_panel()
        st.button("重新开始", on_click=restart_chat, key="demo_reset",
                  disabled=bool(pending) or not bool(state.demo_transcript or failed))
        st.chat_input(f"写一句话给{role_name()}…", key="demo_message", on_submit=submit,
                      max_chars=1800, disabled=config is None or bool(pending))
        st.caption("对话仅保留在当前会话。发送的内容会交给模型服务。")
        if loading is not None:
            with loading.container(), st.spinner(f"{name}正在想……"):
                complete_turn(config, pending)


if state.demo_stage == "chat" and state.onboarding_profile is None:
    begin_onboarding()
if state.demo_stage in ("questions", "review") and state.demo_role_name is None:
    open_name_step()
elif state.demo_stage == "review" and not onboarding.is_complete(state.onboarding_draft):
    begin_onboarding()

if state.demo_stage != "welcome":
    header()
if state.demo_stage == "chat":
    room_styles = (ASSETS / "chat-room.css").read_text(encoding="utf-8")
    st.html(f"<style>{archive_font_face()}{room_styles}</style>")
    with st.container(key="demo_workspace"):
        room_panel, chat_panel = st.columns([1.08, 1], gap="medium")
        with room_panel:
            with st.container(key="demo_room"):
                st.html('<h2 class="demo-section-title">童年房间</h2>')
                artwork(caption=False)
        with chat_panel:
            conversation()
    components.html((ASSETS / "chat-room-motion.html").read_text(encoding="utf-8"), height=0)
elif state.demo_stage == "questions":
    render_questions()
elif state.demo_stage == "name":
    render_name_step()
elif state.demo_stage == "review":
    render_review()
else:
    welcome()

if state.demo_stage in ("name", "questions") or state.demo_editing_name:
    components.html((ASSETS / "onboarding-navigation.html").read_text(encoding="utf-8"), height=0)
