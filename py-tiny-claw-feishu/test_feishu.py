"""离线验证：不调用大模型、不连接飞书、不消耗 token。

覆盖：
1. Reporter 抽象类：4 个方法缺一不可；
2. FeishuReporter 的 4 个 on_xxx：发出去的那句话对不对；
3. send_msg 打包的飞书消息体是否正确（需要 lark-oapi）；
4. FeishuBot 收消息：非文本忽略、去掉 @ 标记、chat_id 记对；
5. 引擎在 4 个关键时刻真的通知了汇报员 + 工具输出 200 字截断。
"""

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from internal.engine.loop import AgentEngine
from internal.engine.reporter import Reporter
from internal.feishu.bot import FeishuBot, FeishuReporter, LARK_AVAILABLE
from internal.provider.interface import LLMProvider
from internal.schema.message import (
    BaseTool,
    Message,
    ToolCall,
    ToolDefinition,
    ROLE_ASSISTANT,
)
from internal.tools.registry import RegistryImpl

passed = 0
failed = 0


def check(title: str, actual, expected):
    global passed, failed
    if actual == expected:
        passed += 1
        print(f"  ✅ {title}")
    else:
        failed += 1
        print(f"  ❌ {title}\n     期望: {expected!r}\n     实际:   {actual!r}")


def check_true(title: str, cond: bool):
    check(title, bool(cond), True)


# ---------------------------------------------------------------- 测试替身
class RecordingReporter(FeishuReporter):
    """把 send_msg 换成"记到列表里"，这样不用连飞书也能看发了什么。"""

    def __init__(self):
        super().__init__(client=None, chat_id="chat_1")
        self.sent: list[str] = []

    def send_msg(self, text: str):
        self.sent.append(text)


class EventReporter(Reporter):
    """原样记录引擎传进来的参数，用来验证"引擎发给汇报员的到底是什么"。"""

    def __init__(self):
        self.events: list[tuple] = []

    def on_thinking(self):
        self.events.append(("thinking",))

    def on_tool_call(self, tool_name: str, args: str):
        self.events.append(("tool_call", tool_name, args))

    def on_tool_result(self, tool_name: str, result: str, is_error: bool):
        self.events.append(("tool_result", tool_name, result, is_error))

    def on_message(self, content: str):
        self.events.append(("message", content))


class FakeTool(BaseTool):
    def __init__(self, name: str, output: str = "", error: str = ""):
        self._name = name
        self._output = output
        self._error = error

    def name(self) -> str:
        return self._name

    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self._name,
            description="测试用工具",
            input_schema={
                "type": "object",
                "properties": {"path": {"type": "string"}},
            },
        )

    def execute(self, arguments: str) -> str:
        if self._error:
            raise RuntimeError(self._error)
        return self._output


class ScriptedProvider(LLMProvider):
    """按剧本依次返回消息，模拟模型的思考/行动。"""

    def __init__(self, script: list[Message]):
        self.script = script
        self.calls = 0

    def generate(self, messages, available_tools=None) -> Message:
        resp = self.script[self.calls]
        self.calls += 1
        return resp


def build_engine(tool: BaseTool, script: list[Message], thinking: bool = False) -> AgentEngine:
    registry = RegistryImpl()
    registry.register(tool)
    return AgentEngine(ScriptedProvider(script), registry, "workspace", thinking)


def fake_event(message_type: str, content: dict, chat_id: str = "chat_1"):
    return SimpleNamespace(event=SimpleNamespace(message=SimpleNamespace(
        message_type=message_type,
        content=json.dumps(content, ensure_ascii=False),
        chat_id=chat_id,
    )))


# ---------------------------------------------------------------- 1. Reporter
print("\n[1] Reporter 抽象类：4 个方法缺一不可")
try:
    Reporter()
    check_true("直接实例化 Reporter 应该报 TypeError", False)
except TypeError:
    check_true("直接实例化 Reporter 抛 TypeError（子类必须实现全部方法）", True)

check("抽象方法集合", set(Reporter.__abstractmethods__),
      {"on_thinking", "on_tool_call", "on_tool_result", "on_message"})

# ---------------------------------------------------------------- 2. FeishuReporter
print("\n[2] FeishuReporter：4 个通知分别发什么")
rep = RecordingReporter()
rep.on_thinking()
check("on_thinking", rep.sent[-1], "🤔 模型正在慢思考 (Thinking)...")

rep.on_tool_call("read_file", '{"path": "README.md"}')
check("on_tool_call", rep.sent[-1],
      '🛠️ 正在执行工具: read_file\n参数: {"path": "README.md"}')

rep.on_tool_result("bash", "ls: 找不到文件", True)
check("on_tool_result（失败）", rep.sent[-1], "⚠️ 执行报错 (bash): \nls: 找不到文件")

rep.on_tool_result("bash", "很长的输出……", False)
check("on_tool_result（成功只发成功）", rep.sent[-1], "✅ 执行成功 (bash)")

rep.on_message("README.md 里写的是 hello world。")
check("on_message", rep.sent[-1], "README.md 里写的是 hello world。")

before = len(rep.sent)
rep.on_message("")
check("on_message 空内容不发", len(rep.sent), before)

# ---------------------------------------------------------------- 3. send_msg
print("\n[3] send_msg：打包成飞书文本消息")
if LARK_AVAILABLE:
    class FakeMessageApi:
        def __init__(self):
            self.reqs = []

        def create(self, req):
            self.reqs.append(req)
            return SimpleNamespace(success=lambda: True, code=0, msg="ok")

    api = FakeMessageApi()
    client = SimpleNamespace(im=SimpleNamespace(v1=SimpleNamespace(message=api)))
    FeishuReporter(client=client, chat_id="chat_9").send_msg("你好")
    body = api.reqs[0].request_body
    check("receive_id", body.receive_id, "chat_9")
    check("msg_type", body.msg_type, "text")
    check("content 是 JSON 文本", json.loads(body.content), {"text": "你好"})
    check("receive_id_type", api.reqs[0].receive_id_type, "chat_id")
else:
    print("  ⚠️ 未安装 lark-oapi，跳过 send_msg 打包测试（pip install lark-oapi 后可跑）")

# ---------------------------------------------------------------- 4. FeishuBot 收
print("\n[4] FeishuBot：非文本忽略、去掉 @ 标记、记下 chat_id")
bot = FeishuBot.__new__(FeishuBot)   # 绕过 __init__，不创建真实飞书客户端
received = []
bot.handle_agent_run = lambda chat_id, prompt: received.append((chat_id, prompt))

bot.on_message_receive(fake_event("text", {"text": "@_user_1 帮我看看 README.md"}))
time.sleep(0.05)
check("群里 @机器人 的消息", received[-1], ("chat_1", "帮我看看 README.md"))

bot.on_message_receive(fake_event("text", {"text": "帮我用 bash 查一下内网 IP"}, chat_id="chat_2"))
time.sleep(0.05)
check("私聊消息", received[-1], ("chat_2", "帮我用 bash 查一下内网 IP"))

before = len(received)
bot.on_message_receive(fake_event("image", {}))
time.sleep(0.05)
check("图片消息被忽略", len(received), before)

# ---------------------------------------------------------------- 5. 引擎通知
print("\n[5] 引擎在关键时刻通知汇报员（含 200 字截断）")
script = [
    Message(role=ROLE_ASSISTANT, content="我先读一下 README.md",
            tool_calls=[ToolCall("read_file", '{"path": "README.md"}', "call_1")]),
    Message(role=ROLE_ASSISTANT, content="README.md 里写的是 hello world。"),
]
eng = build_engine(FakeTool("read_file", "hello world"), script)
rep = RecordingReporter()
eng.run("帮我看一下 README.md 里面写了什么？", rep)
check("四个时刻的发送顺序", rep.sent, [
    "我先读一下 README.md",
    '🛠️ 正在执行工具: read_file\n参数: {"path": "README.md"}',
    "✅ 执行成功 (read_file)",
    "README.md 里写的是 hello world。",
])

long_output = "A" * 300
script = [
    Message(role=ROLE_ASSISTANT, content="",
            tool_calls=[ToolCall("read_file", '{"path": "big.txt"}', "call_2")]),
    Message(role=ROLE_ASSISTANT, content="读完了。"),
]
eng = build_engine(FakeTool("read_file", long_output), script)
rep = EventReporter()
eng.run("读一下 big.txt", rep)
tool_results = [e for e in rep.events if e[0] == "tool_result"]
check("工具输出超过 200 字被截断", tool_results[0][2], "A" * 200 + "... (已截断)")
check("截断后仍标记为成功", tool_results[0][3], False)

script = [
    Message(role=ROLE_ASSISTANT, content="",
            tool_calls=[ToolCall("read_file", '{"path": "none.txt"}', "call_3")]),
    Message(role=ROLE_ASSISTANT, content="文件不存在。"),
]
eng = build_engine(FakeTool("read_file", error="文件不存在: none.txt"), script)
rep = RecordingReporter()
eng.run("读一下 none.txt", rep)
check("工具报错也通知汇报员", rep.sent[1],
      "⚠️ 执行报错 (read_file): \n工具执行异常: 文件不存在: none.txt")

print("\n[6] 慢思考开启时先通知 on_thinking")
script = [
    Message(role=ROLE_ASSISTANT, content="先想想怎么查"),
    Message(role=ROLE_ASSISTANT, content="直接回答你：hello world。"),
]
eng = build_engine(FakeTool("read_file", "hello world"), script, thinking=True)
rep = RecordingReporter()
eng.run("你好", rep)
check("on_thinking 是第一条", rep.sent[0], "🤔 模型正在慢思考 (Thinking)...")
check("慢思考内部推理不外发", len(rep.sent), 2)

print("\n[7] 没有汇报员时引擎也能跑（reporter=None）")
eng = build_engine(FakeTool("read_file", "hello"), [
    Message(role=ROLE_ASSISTANT, content="OK"),
])
eng.run("你好")
check_true("reporter=None 正常运行", True)

print(f"\n========== 结果：{passed} 通过 / {failed} 失败 ==========")
sys.exit(1 if failed else 0)
