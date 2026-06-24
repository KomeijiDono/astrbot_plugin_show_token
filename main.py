import time
from typing import Any

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.provider import LLMResponse
from astrbot.api.star import Context, Star, register
from astrbot.core.message.components import Plain


PLUGIN_NAME = "astrbot_plugin_token_calculator"
DEFAULT_OUTPUT_TEMPLATE = (
    "\n\n(completion_tokens:{completion_tokens}, "
    "prompt_tokens:{prompt_tokens}, total_tokens:{total_tokens})"
)


@register(
    "TokenCalculator",
    "rinen0721",
    "计算并显示 Token 消耗的插件，部分 provider 可用",
    "1.0.0",
    "https://github.com/rinen0721/astrbot_plugin_token_calculator",
)
class TokenCalculator(Star):
    _runtime_enabled: bool | None = None
    _last_toggle_key: str | None = None
    _last_toggle_at: float = 0.0
    _toggle_dedupe_seconds: float = 2.0

    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        if TokenCalculator._runtime_enabled is None:
            TokenCalculator._runtime_enabled = self._config_bool("enabled", True)
        self._pending_token_messages: dict[int, str] = {}

    def _config_get(self, key: str, default: Any) -> Any:
        return self.config.get(key, default)

    def _config_bool(self, key: str, default: bool) -> bool:
        value = self._config_get(key, default)
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() not in {"0", "false", "no", "off", ""}
        return bool(value)

    def _config_list(self, key: str, default: list[str] | None = None) -> list[str]:
        value = self._config_get(key, default or [])
        if isinstance(value, list):
            items = value
        elif isinstance(value, str):
            normalized = value.replace("\n", ",").replace(";", ",").replace("，", ",")
            items = normalized.split(",")
        else:
            items = []
        return [str(item).strip() for item in items if str(item).strip()]

    def _is_enabled(self) -> bool:
        return self._config_bool("enabled", True) and bool(
            TokenCalculator._runtime_enabled
        )

    def _append_to_reply(self) -> bool:
        return self._config_bool("append_to_reply", True)

    def _command_toggle_enabled(self) -> bool:
        return self._config_bool("command_toggle_enabled", True)

    def _get_sender_id(self, event: AstrMessageEvent) -> str:
        get_sender_id = getattr(event, "get_sender_id", None)
        if callable(get_sender_id):
            try:
                return str(get_sender_id() or "").strip()
            except Exception:
                return ""
        return ""

    def _get_global_admin_ids(self) -> set[str]:
        get_config = getattr(self.context, "get_config", None)
        if not callable(get_config):
            return set()
        try:
            base_config = get_config()
        except Exception:
            return set()
        if not isinstance(base_config, dict):
            return set()
        admins = base_config.get("admins_id", [])
        if not isinstance(admins, list):
            return set()
        return {str(admin).strip() for admin in admins if str(admin).strip()}

    def _can_manage_plugin(self, event: AstrMessageEvent) -> bool:
        sender_id = self._get_sender_id(event)
        if not sender_id:
            return False

        if sender_id in self._get_global_admin_ids():
            return True

        if not self._config_bool("manager_whitelist_enabled", False):
            return True

        manager_whitelist = set(self._config_list("manager_whitelist", []))
        return sender_id in manager_whitelist

    def _get_message_text(self, event: AstrMessageEvent) -> str:
        message_text = getattr(event, "message_str", "")
        if callable(message_text):
            try:
                message_text = message_text()
            except Exception:
                message_text = ""
        return str(message_text or "").strip()

    def _custom_commands(self) -> set[str]:
        commands = self._config_list("custom_commands", ["tc"])
        normalized: set[str] = set()
        for command in commands:
            clean = command.strip()
            if not clean:
                continue
            normalized.add(clean.lower())
            normalized.add(clean.lstrip("/").lower())
            normalized.add(f"/{clean.lstrip('/').lower()}")
        normalized.discard("")
        normalized.discard("/cacutoken")
        normalized.discard("cacutoken")
        return normalized

    def _matches_custom_command(self, event: AstrMessageEvent) -> bool:
        text = self._get_message_text(event).lower()
        if not text:
            return False
        return text in self._custom_commands()

    def _command_key(self, event: AstrMessageEvent) -> str:
        message_obj = getattr(event, "message_obj", None)
        message_id = getattr(message_obj, "message_id", None)

        sender_id = self._get_sender_id(event)
        message_text = self._get_message_text(event)

        if sender_id is not None or message_text:
            return f"command:{sender_id}:{message_text or 'CacuToken'}"
        if message_id:
            return f"message:{message_id}"
        return "command:CacuToken"

    def _should_toggle_for_command(self, event: AstrMessageEvent) -> bool:
        key = self._command_key(event)
        now = time.monotonic()
        if (
            key == TokenCalculator._last_toggle_key
            and now - TokenCalculator._last_toggle_at
            <= TokenCalculator._toggle_dedupe_seconds
        ):
            return False

        TokenCalculator._last_toggle_key = key
        TokenCalculator._last_toggle_at = now
        return True

    @staticmethod
    def _status_message() -> str:
        if TokenCalculator._runtime_enabled:
            return "已开启 Token 统计"
        return "已关闭 Token 统计"

    def _format_token_message(
        self,
        completion_tokens: Any,
        prompt_tokens: Any,
        total_tokens: Any,
    ) -> str:
        template = str(self._config_get("output_template", DEFAULT_OUTPUT_TEMPLATE))
        try:
            return template.format(
                completion_tokens=completion_tokens,
                prompt_tokens=prompt_tokens,
                total_tokens=total_tokens,
            )
        except Exception as exc:
            logger.warning(
                f"[{PLUGIN_NAME}] output_template 格式化失败，使用默认模板: {exc}"
            )
            return DEFAULT_OUTPUT_TEMPLATE.format(
                completion_tokens=completion_tokens,
                prompt_tokens=prompt_tokens,
                total_tokens=total_tokens,
            )

    @staticmethod
    def _usage_get(usage: Any, key: str) -> Any:
        if isinstance(usage, dict):
            return usage.get(key)
        return getattr(usage, key, None)

    @filter.command("CacuToken")
    async def CacuToken(self, event: AstrMessageEvent):
        """输入 /CacuToken 临时开启或关闭 Token 统计。"""
        async for result in self._handle_toggle_command(event):
            yield result

    @filter.event_message_type(filter.EventMessageType.ALL, priority=999)
    async def custom_toggle_command(self, event: AstrMessageEvent) -> None:
        if not self._matches_custom_command(event):
            return

        response = None
        async for result in self._handle_toggle_command(event):
            response = result
        if response is not None:
            event.set_result(response)
        event.stop_event()

    async def _handle_toggle_command(self, event: AstrMessageEvent):
        self._pending_token_messages.pop(id(event), None)

        if not self._command_toggle_enabled():
            yield event.plain_result("Token 统计命令切换已在配置中禁用")
            return

        if not self._can_manage_plugin(event):
            if self._config_bool("unauthorized_reply_enabled", False):
                yield event.plain_result("你没有权限管理 Token 统计插件")
            return

        if not self._config_bool("enabled", True):
            TokenCalculator._runtime_enabled = False
            yield event.plain_result("Token 统计已在配置中关闭，请先在插件配置页启用")
            return

        if self._should_toggle_for_command(event):
            TokenCalculator._runtime_enabled = not bool(
                TokenCalculator._runtime_enabled
            )

        yield event.plain_result(self._status_message())

    @filter.on_llm_response()
    async def on_llm_resp(self, event: AstrMessageEvent, resp: LLMResponse) -> None:
        event_key = id(event)
        self._pending_token_messages.pop(event_key, None)

        if not self._is_enabled() or not self._append_to_reply():
            return

        try:
            completion = getattr(resp, "raw_completion", None)
            usage = getattr(completion, "usage", None) if completion is not None else None
            if usage is None:
                logger.debug(
                    f"[{PLUGIN_NAME}] 当前 provider 未返回 token usage，跳过追加"
                )
                return

            completion_tokens = self._usage_get(usage, "completion_tokens")
            prompt_tokens = self._usage_get(usage, "prompt_tokens")
            total_tokens = self._usage_get(usage, "total_tokens")
            if (
                completion_tokens is None
                and prompt_tokens is None
                and total_tokens is None
            ):
                logger.debug(
                    f"[{PLUGIN_NAME}] token usage 缺少可用字段，跳过追加"
                )
                return

            self._pending_token_messages[event_key] = self._format_token_message(
                completion_tokens=completion_tokens,
                prompt_tokens=prompt_tokens,
                total_tokens=total_tokens,
            )
        except Exception as exc:
            logger.warning(f"[{PLUGIN_NAME}] 获取 token usage 失败: {exc}")

    @filter.on_decorating_result()
    async def on_decorating_result(self, event: AstrMessageEvent) -> None:
        token_message = self._pending_token_messages.pop(id(event), None)
        if not token_message or not self._is_enabled() or not self._append_to_reply():
            return

        try:
            result = event.get_result()
            if result is None:
                return
            result.chain.append(Plain(token_message))
        except Exception as exc:
            logger.warning(f"[{PLUGIN_NAME}] 追加 token usage 到回复失败: {exc}")
