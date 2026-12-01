"""项目内部统一的数据结构：消息、工具定义、工具调用与工具结果。"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

# 角色常量
ROLE_SYSTEM = "system"
ROLE_USER = "user"
ROLE_ASSISTANT = "assistant"
ROLE_TOOL = "tool"


@dataclass
class ToolCall:
    """模型请求的一次工具调用。"""

    name: str
    arguments: str          # 原始 JSON 字符串，例如 '{"path": "a.txt"}'
    tool_call_id: str = ""


@dataclass
class Message:
    """引擎内部统一的对话消息。

    tool_calls 用 field(default_factory=list) 给默认值，
    否则 list 默认值会被所有实例共享，追加时会串数据。
    """

    role: str
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str = ""   # 非空表示这条是回填给模型的工具结果


@dataclass
class ToolDefinition:
    """给模型看的工具说明书。"""

    name: str
    description: str
    input_schema: dict


@dataclass
class ToolResult:
    """工具执行结果。output 给汇报员看，content 回填给模型。"""

    tool_call_id: str
    content: str
    output: str = ""
    is_error: bool = False


class BaseTool(ABC):
    """所有工具的统一接口。"""

    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    def definition(self) -> ToolDefinition:
        ...

    @abstractmethod
    def execute(self, arguments: str) -> str:
        ...


class Registry(ABC):
    """工具注册表。"""

    @abstractmethod
    def register(self, tool: BaseTool) -> None:
        ...

    @abstractmethod
    def get_available_tools(self) -> list[ToolDefinition]:
        ...

    @abstractmethod
    def execute(self, call: ToolCall) -> ToolResult:
        ...
