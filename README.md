# TinyClaw 终端版微型编程智能体

## 项目结构

```
py-tiny-claw/
├── cmd/
│   └── claw/
│       ├── __init__.py
│       ├── main.py          # 终端对话入口
│       ├── engine.py         # ReAct 引擎（两阶段）
│       ├── registry.py       # 工具注册表
│       ├── llm.py            # 大模型调用封装
│       └── tools/
│           ├── __init__.py
│           ├── file_tools.py # read_file / write_file / edit_file
│           └── bash_tool.py  # bash 命令执行
├── workspace/               # 工作目录，所有文件操作都在这里
├── .env.example             # 环境变量示例
└── requirements.txt         # Python 依赖
```

## 快速开始

1. 安装依赖：
   ```
   pip install -r requirements.txt
   ```

2. 配置 API Key：
   复制 `.env.example` 为 `.env`，填入你的 `LLM_API_KEY` 和其他配置

3. 运行：
   ```
   python -m cmd.claw.main
   ```

## 功能说明

### 四项核心任务
1. **终端对话模式**：循环输入问题，exit 退出
2. **两阶段 ReAct**：先慢思考做规划，再进入"思考→行动→观察"循环
3. **工具与 Registry**：read_file / write_file / edit_file / bash 四个工具统一注册执行
4. **只读并发、涉写串行**：多个只读工具同时执行，写工具按顺序执行

### 工具列表
| 工具 | 说明 | 类型 |
|---|---|---|
| read_file | 读取文件内容 | 只读（可并发） |
| write_file | 写入文件 | 写（串行） |
| edit_file | 编辑文件内容 | 写（串行） |
| bash | 执行 shell 命令 | 写（串行） |

## 课程实验：第 9 章 飞书集成 + 第 10 章 终端模式

目录 `py-tiny-claw-ch9-ch10/` 是 AI 智能体开发基础第 9、10 章两个实验合一的完整代码：

- `internal/engine/reporter.py`：Reporter 汇报接口（4 个抽象方法）
- `internal/engine/feishu` 之外的 `internal/feishu/bot.py`：FeishuBot 收 + FeishuReporter 发（第 9 章）
- `internal/engine/terminal_reporter.py`：TerminalReporter 打印到终端（第 10 章）
- `cmd/claw/main.py`：`RUN_MODE` 在 `feishu` / `terminal` 之间切换
- `test_feishu.py`、`test_terminal.py`：两套离线验证（不联网、不消耗 token）
- `实验报告-飞书集成.md`、`实验报告-终端模式.md`：实验记录与思考题

```bash
cd py-tiny-claw-ch9-ch10
pip install -r requirements.txt
python test_feishu.py
python test_terminal.py
python cmd/claw/main.py            # 终端模式
python cmd/claw/main.py feishu     # 飞书模式
```
