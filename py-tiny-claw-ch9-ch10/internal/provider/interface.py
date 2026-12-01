from abc import ABC, abstractmethod

from internal.schema.message import Message, ToolDefinition


class LLMProvider(ABC):
    """大模型提供方的统一接口：传一批消息进去，拿一条消息回来。"""

    @abstractmethod
    def generate(
        self,
        messages: list[Message],
        available_tools: list[ToolDefinition] | None = None,
    ) -> Message:
        ...
