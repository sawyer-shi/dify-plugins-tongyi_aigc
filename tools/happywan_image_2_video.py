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
    process_happywan_image,
    validate_happywan_media,
)

logger = logging.getLogger(__name__)


class HappyWanImage2VideoTool(HappyWanMixin, Tool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        """
        HappyWan all-in-one image-to-video tool (first frame / last frame / first+last frame).
        """
        logger.info("Starting HappyWan image-to-video task")

        try:
            api_key = self.runtime.credentials.get("api_key")
            if not api_key:
                msg = "❌ API密钥未配置"
                logger.error(msg)
                yield self.create_text_message(msg)
                return

            model = str(tool_parameters.get("model") or HAPPYWAN_DEFAULT_MODEL).strip()

            first_frame = process_happywan_image(
                tool_parameters.get("image_input") or tool_parameters.get("img_url")
            )
            last_frame = process_happywan_image(
                tool_parameters.get("last_frame_input")
                or tool_parameters.get("last_frame_url")
            )
            if not first_frame and not last_frame:
                msg = "❌ 请上传有效的首帧或尾帧图片"
                logger.warning(msg)
                yield self.create_text_message(msg)
                return

            media: list[dict[str, str]] = []
            if first_frame:
                media.append({"type": "first_frame", "url": first_frame})
            if last_frame:
                media.append({"type": "last_frame", "url": last_frame})

            validation_error = validate_happywan_media(media, task_type="auto")
            if validation_error:
                yield self.create_text_message(validation_error)
                return

            prompt = str(tool_parameters.get("prompt") or "").strip()
            if prompt:
                prompt = prompt[:HAPPYWAN_PROMPT_LIMIT]

            payload: dict[str, Any] = {
                "model": model,
                "input": {"media": media},
                "parameters": build_happywan_parameters(
                    tool_parameters, task_type="auto"
                ),
            }
            if prompt:
                payload["input"]["prompt"] = prompt

            yield self.create_text_message("🚀 HappyWan图生视频任务启动中...")
            yield self.create_text_message(f"🤖 使用模型: {model}")
            if prompt:
                yield self.create_text_message(
                    f"📝 提示词: {prompt[:100]}{'...' if len(prompt) > 100 else ''}"
                )
            frame_desc = []
            if first_frame:
                frame_desc.append("首帧")
            if last_frame:
                frame_desc.append("尾帧")
            yield self.create_text_message(f"🖼️ 帧类型: {'+'.join(frame_desc)}")
            yield self.create_text_message("⏳ 正在连接通义API...")

            yield from self._happywan_submit(payload, api_key, model)

        except Exception as err:
            error_msg = f"❌ 生成视频时出现未预期错误: {str(err)}"
            logger.exception(error_msg)
            yield self.create_text_message(error_msg)
