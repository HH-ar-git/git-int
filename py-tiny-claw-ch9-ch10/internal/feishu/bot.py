"""飞书机器人的"收"和"发"。

FeishuBot    负责收：收到飞书消息，取出文字和 chat_id，开线程交给引擎。
FeishuReporter 负责发：把引擎的运行过程按 chat_id 发回同一个聊天窗口。
"""

import json
import re
import threading

try:
    import lark_oapi as lark
    from lark_oapi.api.im.v1 import (
        CreateMessageRequest,
        CreateMessageRequestBody,
        P2ImMessageReceiveV1,
    )

    LARK_AVAILABLE = True
except ImportError:  # 没装 lark-oapi 时仍然允许 import 本模块（离线测试用）
    lark = None
    CreateMessageRequest = None
    CreateMessageRequestBody = None
    P2ImMessageReceiveV1 = None
    LARK_AVAILABLE = False

from internal.engine.loop import AgentEngine
from internal.engine.reporter import Reporter


class FeishuBot:
    """收消息：长连接收到事件后，把文字丢给引擎去干活。"""

    def __init__(self, app_id: str, app_secret: str, engine: AgentEngine):
        if not LARK_AVAILABLE:
            raise RuntimeError("未安装 lark-oapi，无法启动飞书机器人：pip install lark-oapi")
        self.app_id = app_id
        self.app_secret = app_secret
        self.engine = engine
        self.client = (
            lark.Client.builder()
            .app_id(app_id)
            .app_secret(app_secret)
            .build()
        )

    def get_event_dispatcher(self):
        """注册"接收消息"事件：飞书把消息推过来时，SDK 会调用 on_message_receive。"""
        return (
            lark.EventDispatcherHandler.builder("", "")
            .register_p2_im_message_receive_v1(self.on_message_receive)
            .build()
        )

    def on_message_receive(self, event: "P2ImMessageReceiveV1") -> None:
        """每当有人给机器人发消息（私聊或群里 @ 它），SDK 就会调用这个函数。"""
        message = event.event.message

        # 1. 非文本消息（图片、文件等）直接忽略
        if message.message_type != "text":
            print(f"[Feishu] 忽略非文本消息: {message.message_type}")
            return

        # 2. 取出文字：{"text": "@_user_1 帮我看看 README.md"}
        text = json.loads(message.content).get("text", "")

        # 3. 去掉群里 @机器人 留下的标记
        text = re.sub(r"@_user_\d+", "", text).strip()

        # 4. 记下来自哪个聊天窗口，回消息时要发回这里
        chat_id = message.chat_id
        print(f"[Feishu] 收到消息（chat_id={chat_id}）: {text}")

        # 5. 开新线程在后台跑 Agent：不让"干活"卡住收消息的主线程
        threading.Thread(
            target=self.handle_agent_run,
            args=(chat_id, text),
            daemon=True,
        ).start()

    def handle_agent_run(self, chat_id: str, prompt: str):
        """运行在新线程里，是真正干活的地方。"""
        reporter = FeishuReporter(client=self.client, chat_id=chat_id)
        try:
            self.engine.run(prompt, reporter)
        except Exception as e:
            reporter.send_msg(f"❌ Agent 运行崩溃: {e}")

    def start(self):
        """用长连接接收事件：程序主动连飞书，不需要公网地址。"""
        ws_client = lark.ws.Client(
            self.app_id,
            self.app_secret,
            event_handler=self.get_event_dispatcher(),
            log_level=lark.LogLevel.INFO,
        )
        print("🚀 py-tiny-claw 飞书机器人已启动，正在通过长连接接收事件...")
        ws_client.start()   # 阻塞，一直听消息


class FeishuReporter(Reporter):
    """发消息：把引擎的 4 个通知变成一句话，发回飞书聊天窗口。"""

    def __init__(self, client, chat_id: str):
        self.client = client
        self.chat_id = chat_id

    def send_msg(self, text: str):
        if not LARK_AVAILABLE:
            raise RuntimeError("未安装 lark-oapi，无法发送飞书消息：pip install lark-oapi")

        body = (
            CreateMessageRequestBody.builder()
            .receive_id(self.chat_id)
            .msg_type("text")
            .content(json.dumps({"text": text}, ensure_ascii=False))
            .build()
        )
        req = (
            CreateMessageRequest.builder()
            .receive_id_type("chat_id")
            .request_body(body)
            .build()
        )
        resp = self.client.im.v1.message.create(req)
        if not resp.success():
            print(f"[Feishu] 发送失败: code={resp.code}, msg={resp.msg}")

    def on_thinking(self):
        self.send_msg("🤔 模型正在慢思考 (Thinking)...")

    def on_tool_call(self, tool_name: str, args: str):
        self.send_msg(f"🛠️ 正在执行工具: {tool_name}\n参数: {args}")

    def on_tool_result(self, tool_name: str, result: str, is_error: bool):
        if is_error:
            self.send_msg(f"⚠️ 执行报错 ({tool_name}): \n{result}")
        else:
            # 成功时只发"成功"，不发完整输出，避免刷屏
            self.send_msg(f"✅ 执行成功 ({tool_name})")

    def on_message(self, content: str):
        if content == "":
            return
        self.send_msg(content)
