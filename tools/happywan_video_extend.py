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
    split_happywan_urls,
    validate_happywan_media,
)

logger = logging.getLogger(__name__)


class HappyWanVideoExtendTool(HappyWanMixin, Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        """
        HappyWan all-in-one video extension tool (reference_task_type=extend).
        """
        logger.info("Starting HappyWan video-extend task")

        try:
            api_key = self.runtime.credentials.get("api_key")
            if not api_key:
                msg = "❌ API密钥未配置"
                logger.error(msg)
                yield self.create_text_message(msg)
                return

            model = str(tool_parameters.get("model") or HAPPYWAN_DEFAULT_MODEL).strip()

            video_urls = split_happywan_urls(
                tool_parameters.get("video_urls") or tool_parameters.get("video_url")
            )
            if not video_urls:
                msg = "❌ 请提供待延长的视频URL"
                logger.warning(msg)
                yield self.create_text_message(msg)
                return

            media: list[dict[str, str]] = []
            for url in video_urls:
                media.append({"type": "reference_video", "url": url.strip()})

            validation_error = validate_happywan_media(media, task_type="extend")
            if validation_error:
                yield self.create_text_message(validation_error)
                return

            prompt = str(tool_parameters.get("prompt") or "").strip()
            if not prompt:
                msg = "❌ 请输入延长意图提示词"
                logger.warning(msg)
                yield self.create_text_message(msg)
                return
            prompt = prompt[:HAPPYWAN_PROMPT_LIMIT]

            payload: dict[str, Any] = {
                "model": model,
                "input": {"media": media, "prompt": prompt},
                "parameters": build_happywan_parameters(
                    tool_parameters,
                    task_type="extend",
                    force_adaptive_ratio=True,
                ),
            }

            yield self.create_text_message("🚀 HappyWan视频延长任务启动中...")
            yield self.create_text_message(f"🤖 使用模型: {model}")
            yield self.create_text_message(
                f"📝 延长指令: {prompt[:100]}{'...' if len(prompt) > 100 else ''}"
            )
            yield self.create_text_message(f"🎬 待延长视频数量: {len(video_urls)}")
            yield self.create_text_message(
                "ℹ️ 视频延长任务固定为自适应宽高比，素材仅支持视频"
            )
            yield self.create_text_message("⏳ 正在连接通义API...")

            yield from self._happywan_submit(payload, api_key, model)

        except Exception as err:
            error_msg = f"❌ 视频延长时出现未预期错误: {str(err)}"
            logger.exception(error_msg)
            yield self.create_text_message(error_msg)
