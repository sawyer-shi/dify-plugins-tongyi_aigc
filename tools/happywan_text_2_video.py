# author: sawyer-shi

import logging
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools._happywan import (
    HAPPYWAN_DEFAULT_MODEL,
    HAPPYWAN_PROMPT_LIMIT,
    HappyWanMixin,
    build_happywan_parameters,
)

logger = logging.getLogger(__name__)


class HappyWanText2VideoTool(HappyWanMixin, Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        """
        HappyWan all-in-one text-to-video tool (async submit).
        """
        logger.info("Starting HappyWan text-to-video task")

        try:
            api_key = self.runtime.credentials.get("api_key")
            if not api_key:
                msg = "❌ API密钥未配置"
                logger.error(msg)
                yield self.create_text_message(msg)
                return

            model = str(tool_parameters.get("model") or HAPPYWAN_DEFAULT_MODEL).strip()
            prompt = str(tool_parameters.get("prompt") or "").strip()
            if not prompt:
                msg = "❌ 请输入提示词"
                logger.warning(msg)
                yield self.create_text_message(msg)
                return
            prompt = prompt[:HAPPYWAN_PROMPT_LIMIT]

            payload: dict[str, Any] = {
                "model": model,
                "input": {"prompt": prompt},
                "parameters": build_happywan_parameters(
                    tool_parameters, task_type="auto"
                ),
            }

            yield self.create_text_message("🚀 HappyWan文生视频任务启动中...")
            yield self.create_text_message(f"🤖 使用模型: {model}")
            yield self.create_text_message(
                f"📝 提示词: {prompt[:100]}{'...' if len(prompt) > 100 else ''}"
            )
            yield self.create_text_message("⏳ 正在连接通义API...")

            yield from self._happywan_submit(payload, api_key, model)

        except Exception as err:
            error_msg = f"❌ 生成视频时出现未预期错误: {str(err)}"
            logger.exception(error_msg)
            yield self.create_text_message(error_msg)
