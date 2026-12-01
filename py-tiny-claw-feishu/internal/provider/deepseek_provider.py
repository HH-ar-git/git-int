import os

from openai import OpenAI

from internal.provider.interface import LLMProvider
from internal.schema.message import (
    Message,
    ToolCall,
    ToolDefinition,
    ROLE_SYSTEM,
    ROLE_USER,
    ROLE_ASSISTANT,
    ROLE_TOOL,
)


class OpenAIProvider(LLMProvider):
    """DeepSeek 走的是 OpenAI 兼容协议，所以直接复用 OpenAI 客户端。"""

    def __init__(self, client: OpenAI, model: str):
        self.client = client
        self.model = model

    @staticmethod
    def _to_openai_messages(msgs: list[Message]) -> list[dict]:
        """内部 Message -> OpenAI 消息格式。"""
        out: list[dict] = []
        for msg in msgs:
            if msg.role == ROLE_SYSTEM:
                out.append({"role": "system", "content": msg.content})
            elif msg.role == ROLE_USER:
                # tool_call_id 不为空，说明这条其实是工具结果
                if msg.tool_call_id:
                    out.append({
                        "role": "tool",
                        "content": msg.content,
                        "tool_call_id": msg.tool_call_id,
                    })
                else:
                    out.append({"role": "user", "content": msg.content})
            elif msg.role == ROLE_ASSISTANT:
                item = {"role": "assistant", "content": msg.content or ""}
                if msg.tool_calls:
                    item["tool_calls"] = [
                        {
                            "id": tc.tool_call_id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": tc.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ]
                out.append(item)
            elif msg.role == ROLE_TOOL:
                out.append({
                    "role": "tool",
                    "content": msg.content,
                    "tool_call_id": msg.tool_call_id,
                })
        return out

    @staticmethod
    def _to_openai_tools(tools: list[ToolDefinition]) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": td.name,
                    "description": td.description,
                    "parameters": td.input_schema,
                },
            }
            for td in tools
        ]

    def generate(
        self,
        msgs: list[Message],
        available_tools: list[ToolDefinition] | None = None,
    ) -> Message:
        params = {
            "model": self.model,
            "messages": self._to_openai_messages(msgs),
            "temperature": 0,
        }
        if available_tools:
            params["tools"] = self._to_openai_tools(available_tools)
            params["tool_choice"] = "auto"

        resp = self.client.chat.completions.create(**params)
        if not resp.choices:
            raise RuntimeError("API 返回空 choices")

        choice = resp.choices[0].message
        result = Message(role=ROLE_ASSISTANT, content=choice.content or "")
        for tc in choice.tool_calls or []:
            result.tool_calls.append(ToolCall(
                name=tc.function.name,
                arguments=tc.function.arguments,
                tool_call_id=tc.id,
            ))
        return result


def new_deepseek_provider(model: str = "deepseek-chat") -> OpenAIProvider:
    """构造 DeepSeek Provider：API Key 只从环境变量读，不写进代码。"""
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("环境变量 DEEPSEEK_API_KEY 未设置，请先配置！")
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    return OpenAIProvider(client, model)
