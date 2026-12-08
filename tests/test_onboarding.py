import json
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import demo_runtime
import model
import onboarding


def sample_answers(interest="画画", memory="我和表姐在院子里折过一只黄色纸船。"):
    draft = onboarding.empty_draft()
    draft["temperament"]["choices"] = ["好奇"]
    draft["interests"]["choices"] = [interest]
    draft["memory"]["text"] = memory
    draft["keep"]["text"] = "喜欢先观察小细节"
    draft["relationship"]["choices"] = ["轻松聊天"]
    draft["boundaries"]["text"] = "考试排名"
    return draft


class OnboardingTest(TestCase):
    def test_required_fields_and_explicit_confirmation(self):
        self.assertFalse(onboarding.is_complete(onboarding.empty_draft()))
        draft = sample_answers()
        self.assertTrue(onboarding.is_complete(draft))
        self.assertEqual(onboarding.confirm(draft, memory_confirmed=False).memory, "")
        self.assertEqual(onboarding.confirm(draft, memory_confirmed=True).memory, draft["memory"]["text"])

    def test_live_payload_keeps_sources_and_profiles_separate(self):
        a = onboarding.confirm(sample_answers(memory=""), memory_confirmed=False)
        b = onboarding.confirm(sample_answers("折纸"), memory_confirmed=True)
        history = [{"role": "user", "content": "我们来编一个假的故事。"},
                   {"role": "assistant", "content": "纸船飞到了屋顶。"}]
        question = "你平时最喜欢玩什么？"
        first = demo_runtime.build_messages({}, [], history, question, onboarding_profile=a)
        second = demo_runtime.build_messages({}, [], history, question, onboarding_profile=b)
        self.assertEqual(first[0], {"role": "system", "content": demo_runtime.DEMO_PERSONA})
        self.assertEqual(first[2:-1], history)
        self.assertEqual(first[-1], {"role": "user", "content": question})
        ca, cb = [json.loads(messages[1]["content"].split("\n", 1)[1]) for messages in (first, second)]
        self.assertEqual(ca["A 用户确认的真实童年经历"], [])
        self.assertEqual(cb["A 用户确认的真实童年经历"][0]["内容"], b.memory)
        self.assertEqual(ca["B 用户确认的兴趣偏好性格"]["本轮相关兴趣"], ["画画"])
        self.assertEqual(cb["B 用户确认的兴趣偏好性格"]["本轮相关兴趣"], ["折纸"])
        self.assertEqual(cb["C 本会话的故事和想象"]["历史序号"], [1, 2])
        self.assertEqual(ca["D 模型推测或未证实的助手历史"]["历史序号"], [])
        self.assertNotIn("公交", first[1]["content"])
        unrelated = demo_runtime.build_messages({}, [], [], "你喜欢软饼干还是脆饼干？", onboarding_profile=a)
        context = json.loads(unrelated[1]["content"].split("\n", 1)[1])
        self.assertNotIn("本轮相关兴趣", context["B 用户确认的兴趣偏好性格"])

    def test_unconfirmed_flow_cannot_open_chat(self):
        config = model.ModelConfig("openai", "https://api.openai-proxy.org/v1/chat/completions",
                                   "gpt-4.1-mini", "offline-fixture")
        with patch.object(demo_runtime, "load_config", return_value=config), patch.object(model, "chat") as remote:
            app = AppTest.from_file("demo_app.py").run()
            app.session_state["demo_stage"] = "chat"
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.chat_input)
            remote.assert_not_called()

    def test_forms_edit_and_restart_stay_in_session(self):
        config = model.ModelConfig("openai", "https://api.openai-proxy.org/v1/chat/completions",
                                   "gpt-4.1-mini", "offline-fixture")

        def click(app, label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        with patch.object(demo_runtime, "load_config", return_value=config), patch.object(
            model, "chat", return_value="我喜欢画画。",
        ) as remote:
            app = AppTest.from_file("demo_app.py").run()
            click(app, "开始认识小时候的自己")
            self.assertEqual(app.session_state["demo_stage"], "name")
            self.assertEqual(app.text_input[0].value, "小时候的你")
            app.text_input[0].set_value("  小满  ")
            click(app, "确认名字")
            self.assertEqual(app.session_state["demo_stage"], "questions")
            self.assertEqual(app.session_state["demo_role_name"], "小满")
            click(app, "下一步")
            self.assertEqual(app.session_state["onboarding_step"], 0)
            app.button_group[0].set_value(["好奇"])
            app.text_area[0].set_value("喜欢收集彩色纸片")
            click(app, "上一步")
            self.assertEqual(app.session_state["demo_stage"], "name")
            self.assertEqual(app.text_input[0].value, "小满")
            click(app, "确认名字")
            self.assertEqual(app.button_group[0].value, ["好奇"])
            self.assertEqual(app.text_area[0].value, "喜欢收集彩色纸片")
            click(app, "下一步")
            app.button_group[0].set_value(["画画"])
            click(app, "下一步")
            click(app, "上一步")
            self.assertEqual(app.button_group[0].value, ["画画"])
            click(app, "下一步")
            click(app, "跳过")
            app.text_area[0].set_value("爱看细节")
            click(app, "下一步")
            app.button_group[0].set_value(["轻松聊天"])
            click(app, "下一步")
            click(app, "跳过")
            self.assertEqual(app.session_state["demo_stage"], "review")
            self.assertFalse(app.chat_input)
            remote.assert_not_called()
            click(app, "确认，去见小时候的自己")
            self.assertEqual(app.session_state["onboarding_profile"].interests, ("画画",))
            app.chat_input[0].set_value("你平时最喜欢玩什么？").run()
            self.assertEqual(len(app.chat_message), 2)
            payload = json.loads(remote.call_args.args[0][1]["content"].split("\n", 1)[1])
            self.assertEqual(payload["A 用户确认的真实童年经历"], [])
            self.assertEqual(payload["B 用户确认的兴趣偏好性格"]["本轮相关兴趣"], ["画画"])

            click(app, "修改人格资料")
            click(app, "下一步")
            app.button_group[0].set_value(["搭积木"])
            click(app, "下一步")
            click(app, "下一步")
            click(app, "下一步")
            click(app, "下一步")
            self.assertEqual(app.session_state["onboarding_step"], 5)
            click(app, "完成")
            click(app, "确认，去见小时候的自己")
            self.assertEqual(app.session_state["onboarding_profile"].interests, ("搭积木",))
            self.assertFalse(app.chat_message)
            self.assertEqual(app.session_state["demo_history"], [])

            fresh = AppTest.from_file("demo_app.py").run()
            self.assertIsNone(fresh.session_state["onboarding_profile"])
            click(app, "重新创建童年人格")
            self.assertEqual(app.session_state["demo_stage"], "name")
            self.assertEqual(app.text_input[0].value, "小时候的你")
            app.text_input[0].set_value("")
            click(app, "确认名字")
            self.assertEqual(app.session_state["demo_role_name"], "小时候的你")
            self.assertEqual(app.button_group[0].value, [])
            self.assertIsNone(app.session_state["onboarding_profile"])
