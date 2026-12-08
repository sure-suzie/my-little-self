"""Cloud model adapter shared by the app and the one-message smoke test."""

import argparse
import json
import os
import ssl
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import certifi
from openai import APIConnectionError, APIResponseValidationError, APIStatusError, OpenAI


ROOT = Path(__file__).resolve().parent
SECRETS_PATH = ROOT / ".streamlit" / "secrets.toml"
CHAT_PATH = "/chat/completions"
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"
PROVIDERS = {
    "openai": (OPENAI_DEFAULT_BASE_URL, "gpt-5-mini", "OPENAI_API_KEY"),
    "deepseek": ("https://api.deepseek.com", "deepseek-flash", "DEEPSEEK_API_KEY"),
}


class ModelError(Exception):
    """A safe message that can be shown in the browser without exposing credentials."""


@dataclass(frozen=True)
class ModelConfig:
    provider: str
    url: str
    model: str
    api_key: str = field(repr=False)

    @property
    def base_url(self):
        return self.url.removesuffix(CHAT_PATH)


def load_config(path=None, environ=None):
    config, _ = _resolve_config(
        SECRETS_PATH if path is None else path,
        os.environ if environ is None else environ,
    )
    return config if config.api_key else None


def _openai_base_url(value):
    if not isinstance(value, str):
        raise ModelError("请把 base_url 的值写在双引号里。")
    base_url = value.strip().rstrip("/")
    if not base_url:
        return OPENAI_DEFAULT_BASE_URL
    try:
        url = urlsplit(base_url)
        if (
            url.scheme == "https" and url.hostname and url.username is None
            and not any(char.isspace() or char in "?#\\" for char in base_url)
            and not url.path.endswith(CHAT_PATH)
            and (url.port is None or 0 < url.port <= 65535)
        ):
            return base_url
    except ValueError:
        pass
    raise ModelError("base_url 应填写 HTTPS 基础地址，例如以 /v1 结尾的地址，去掉查询参数和 /chat/completions。")


def _resolve_config(path, env):
    try:
        with path.open("rb") as source:
            secrets = tomllib.load(source)
    except FileNotFoundError:
        secrets = {}
    except (UnicodeError, tomllib.TOMLDecodeError):
        raise ModelError("密钥文件格式有误，请检查 [llm] 和引号，并以 UTF-8 保存。") from None
    except OSError:
        raise ModelError("无法读取密钥文件，请检查文件权限。") from None

    settings = secrets.get("llm", {})
    if not isinstance(settings, dict):
        raise ModelError("请把模型配置写在 [llm] 下面。")
    if any(field in secrets and field not in settings for field in ("provider", "api_key", "base_url", "model")):
        raise ModelError("请把 provider、api_key、base_url 和 model 写在 [llm] 下面。")

    saved_provider = str(settings.get("provider", "openai")).strip().lower()
    provider = env.get("MY_LITTLE_SELF_PROVIDER", "").strip().lower() or saved_provider
    if provider not in PROVIDERS:
        raise ModelError('provider 可填写 "openai" 或 "deepseek"。')
    base_url, default_model, key_variable = PROVIDERS[provider]
    provider_settings = settings if saved_provider == provider else {}
    if provider == "openai":
        base_url = _openai_base_url(provider_settings.get("base_url", ""))
    is_proxy = provider == "openai" and base_url != OPENAI_DEFAULT_BASE_URL
    # Keep official OpenAI credentials scoped to the official endpoint.
    env_key = "" if is_proxy else env.get(key_variable, "").strip()
    key = env_key or provider_settings.get("api_key", "")
    if not isinstance(key, str):
        raise ModelError("请把 api_key 的值写在双引号里。")
    key = key.strip()
    env_model = "" if is_proxy else env.get("MY_LITTLE_SELF_MODEL", "").strip()
    model = env_model or provider_settings.get("model", "")
    if not isinstance(model, str):
        raise ModelError("请把 model 的值写在双引号里。")
    model = model.strip()
    if is_proxy and not model:
        raise ModelError("请在 [llm].model 填写代理平台提供的模型 ID。")
    key_source = "none"
    if key:
        key_source = f"env:{key_variable}" if env_key else "secrets.toml:[llm].api_key"
    return ModelConfig(provider, base_url + CHAT_PATH, model or default_model, key), key_source


def _http_message(status):
    hints = {
        400: "模型参数未被接受，请检查模型 ID 是否支持 Chat Completions。",
        401: "模型密钥未通过验证，请检查密钥与当前接口是否匹配。",
        402: "模型账户余额不足，请检查 API 账户。",
        403: "模型服务拒绝访问，请检查账户和模型权限。",
        404: "模型或接口路由不可用，请检查 Base URL、模型 ID 和权限。",
        405: "当前地址不接受 Chat Completions 请求，请核对 Base URL。",
        422: "模型参数未被接受，请检查模型 ID 是否支持 Chat Completions。",
        429: "模型服务限流或 API 额度不足，请检查账户后重试。",
    }
    return f"HTTP {status}。{hints.get(status, '模型请求失败，请稍后重试。')}"


def chat(messages, config, *, raw=False, minimal=False):
    payload = {"model": config.model, "messages": messages}
    if config.provider == "openai" and config.base_url == OPENAI_DEFAULT_BASE_URL and not minimal:
        payload.update(max_completion_tokens=800, store=False)
        if config.model == "gpt-5-mini" or config.model.startswith("gpt-5-mini-"):
            payload["reasoning_effort"] = "minimal"
    elif config.provider == "deepseek":
        payload.update(max_tokens=320, thinking={"type": "disabled"})

    try:
        if config.provider == "openai":
            # Pass the official default explicitly so OPENAI_BASE_URL cannot redirect its key.
            with OpenAI(api_key=config.api_key, base_url=config.base_url, timeout=30.0, max_retries=0) as client:
                completion = client.chat.completions.create(**payload)
            answer = completion.choices[0].message.content
        else:
            request = Request(
                config.url,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Authorization": "Bearer " + config.api_key, "Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request, timeout=30, context=ssl.create_default_context(cafile=certifi.where())) as response:
                result = json.load(response)
            answer = result["choices"][0]["message"]["content"]
    except APIStatusError as error:
        raise ModelError(_http_message(error.status_code)) from None
    except HTTPError as error:
        raise ModelError(_http_message(error.code)) from None
    except APIResponseValidationError as error:
        raise ModelError(f"HTTP {error.status_code}。接口响应不符合 Chat Completions 格式。") from None
    except (APIConnectionError, URLError, TimeoutError, OSError):
        raise ModelError("连接模型服务失败，未收到 HTTP 状态码。请检查 Base URL 和网络。") from None
    except (AttributeError, ValueError, LookupError, TypeError):
        raise ModelError("接口未返回可读取的 Chat Completions 响应。") from None

    if not isinstance(answer, str) or not answer.strip():
        raise ModelError("模型没有返回文字，请再试一次。")
    return answer if raw else answer.strip()


def _hide_key(text, config):
    return text.replace(config.api_key, "[已隐藏]") if config.api_key else text


def compare_roles(config):
    from agent import PERSONA, build_messages

    question = "工作上有一件事没做好，我是不是很差劲？"
    turn = {"role": "user", "content": question}
    versions = {
        "A 普通 AI": [
            {"role": "system", "content": "你是一个中文对话助手，用 1–3 句话回答。"}, turn,
        ],
        "B 通用儿童角色": [{"role": "system", "content": PERSONA}, turn],
        "C 童年自我": build_messages(
            {"name": "小小的我", "interests": "给玩具画地图", "habits": "遇到新事情会问为什么"},
            [], [], question,
        ),
    }
    print("虚构演示问题：" + question)
    for label, messages in versions.items():
        print(f"\n{label}\n{chat(messages, config)}")



def main():
    parser = argparse.ArgumentParser(description="使用最终项目的模型代码发送一条虚构测试消息")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--diagnose-config", action="store_true", help="显示接口和密钥配置状态")
    modes.add_argument("--smoke", action="store_true")
    modes.add_argument("--compare", action="store_true", help="用一条虚构问题比较三种人格设定")
    args = parser.parse_args()
    try:
        if args.diagnose_config:
            config, key_source = _resolve_config(SECRETS_PATH, os.environ)
            present = bool(config.api_key)
            print(f"provider={config.provider}")
            print(f"model={_hide_key(config.model, config)}")
            print(f"base_url={_hide_key(config.base_url, config)}")
            print(f"api_key_present={'true' if present else 'false'}")
            print(f"api_key_source={key_source}")
            if not present:
                parser.exit(2)
            return
        config = load_config()
        if config is None:
            raise ModelError(f"真实调用待配置。请在 {SECRETS_PATH} 填写 api_key。")
        if args.compare:
            compare_roles(config)
            return
        answer = chat(
            [{"role": "user", "content": "请只回复 OK。"}],
            config,
            raw=True,
            minimal=True,
        )
    except ModelError as error:
        parser.exit(2, f"{error}\n")
    print(_hide_key(f"Chat Completions 已返回文本（{config.provider} / {config.model} / {config.base_url}）", config))
    print(_hide_key(answer, config))


if __name__ == "__main__":
    main()
