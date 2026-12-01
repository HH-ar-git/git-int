# py-tiny-claw（第 9 章 飞书集成 + 第 10 章 终端模式）

一套代码，两个实验：

| 实验 | 内容 | 汇报员 | 关键文件 |
|------|------|--------|----------|
| 第 9 章 飞书集成 | 引擎不再自己 print，关键时刻通知汇报员，把过程发回飞书 | `FeishuReporter` | `internal/engine/reporter.py`、`internal/engine/loop.py`、`internal/feishu/bot.py` |
| 第 10 章 终端模式 | 同一个引擎换个汇报员，直接在终端里对话 | `TerminalReporter` | `internal/engine/terminal_reporter.py`、`cmd/claw/main.py` |

```text
                 ┌──> FeishuReporter   ──send_msg──> 飞书聊天窗口
引擎（一行不改）──┤
                 └──> TerminalReporter ──print─────> 终端
```

## 目录结构

```text
py-tiny-claw-feishu/
├── .env.example                  # 环境变量样例，真正的 .env 不要提交
├── requirements.txt
├── README.md
├── 实验报告-飞书集成.md
├── 实验报告-终端模式.md
├── test_feishu.py                # 离线验证：引擎 + FeishuBot + FeishuReporter
├── test_terminal.py              # 离线验证：TerminalReporter + run_terminal
├── cmd/
│   └── claw/
│       └── main.py               # RUN_MODE 切换 feishu / terminal
├── workspace/                    # Agent 只能读写这里
│   └── README.md                 # 给 Agent 读的示例文件
└── internal/
    ├── engine/
    │   ├── reporter.py           # 任务一：Reporter 抽象类（4 个方法）
    │   ├── terminal_reporter.py  # 终端汇报员
    │   └── loop.py               # 任务二：4 个关键时刻通知汇报员
    ├── feishu/
    │   └── bot.py                # 任务三：FeishuBot 收 + FeishuReporter 发
    ├── provider/
    │   ├── interface.py
    │   └── deepseek_provider.py
    ├── schema/
    │   └── message.py
    └── tools/                    # read / write / edit / bash 四大工具
```

## 安装与配置

```bash
pip install -r requirements.txt
```

把 `.env.example` 复制成 `.env`（`.env` 已被 `.gitignore` 忽略，不要提交）：

```text
DEEPSEEK_API_KEY=sk-xxx
FEISHU_APP_ID=cli_xxx        # 只有飞书模式需要
FEISHU_APP_SECRET=xxx        # 只有飞书模式需要
```

## 离线验证（不调用大模型、不消耗 token）

```bash
python test_feishu.py       # 22 项检查
python test_terminal.py     # 22 项检查
```

两个脚本都用测试替身（`FakeTool`、`ScriptedProvider`、`RecordingReporter`、`FakeEngine`）
替代真实模型与飞书客户端，不会联网。

## 运行

```bash
# 终端模式（默认，RUN_MODE = "terminal"）
python cmd/claw/main.py

# 飞书模式（也可以在 main.py 里把 RUN_MODE 改成 "feishu"）
python cmd/claw/main.py feishu
```

终端模式下出现 `💻 终端模式已启动，输入你的问题（输入 exit 退出）`，
输入问题回车即可；`exit` / `quit` / Ctrl+C / Ctrl+D 都能退出。

飞书模式下出现 `🚀 py-tiny-claw 飞书机器人已启动，正在通过长连接接收事件...`，
程序要保持运行，再去开发者后台订阅「接收消息」事件并发布版本。

## 相对教材代码做的几处工程修正

1. `Message.tool_calls` 改用 `field(default_factory=list)`，避免可变默认值被所有实例共享。
2. `ToolCall` / `Message` 的 `tool_call_id` 字段与 Provider 的序列化保持一致，
   修复了原代码里 `ToolCall(id=...)` 与 `tool_call_id=` 对不上、`msg.tool_call_id` 不存在的报错。
3. `RegistryImpl.execute` 同时返回 `content`（回填模型）和 `output`（给汇报员），
   修复了引擎里 `result.output` 取不到值的问题。
4. `loop.py` 只保留一个 `AgentEngine` 类（原文件末尾重复定义，把前面写好的类覆盖掉了）。
5. `BashTool` 在 Windows 上没有 `bash.exe` 时自动退回 PowerShell，并按 UTF-8 → GBK 逐级解码，
   修复了 `ipconfig` 这类中文输出触发的 `UnicodeDecodeError` 与 `stdout=None` 崩溃。
6. `bot.py` 对 `lark-oapi` 做可选导入，未安装时仍能跑离线测试，启动时才给出明确提示。
