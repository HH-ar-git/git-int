"""py-tiny-claw 入口：同一套引擎，两种汇报员。

RUN_MODE:
    "feishu"   —— 启动飞书机器人，在飞书里对话（第 9 章 飞书集成实验）
    "terminal" —— 不连飞书，直接在终端里输入问题（第 10 章 终端模式实验）

也可以在命令行临时指定：python cmd/claw/main.py feishu
"""

import logging
import os
import sys
from pathlib import Path

# 把项目根目录加入模块搜索路径，保证 python cmd/claw/main.py 能 import internal.*
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

from internal.engine.loop import AgentEngine
from internal.engine.terminal_reporter import new_terminal_reporter
from internal.feishu.bot import FeishuBot
from internal.provider.deepseek_provider import new_deepseek_provider
from internal.tools.bash import BashTool
from internal.tools.edit_file import EditFileTool
from internal.tools.read_file import ReadFileTool
from internal.tools.registry import RegistryImpl
from internal.tools.write_file import WriteFileTool

load_dotenv(PROJECT_ROOT / ".env")

# 运行模式：改这一行，或者在命令行传参覆盖
RUN_MODE = "terminal"


def build_engine() -> AgentEngine:
    """装配引擎：挂载四大工具，工作区锁定在 workspace/，关闭慢思考省 token。"""
    if not os.getenv("DEEPSEEK_API_KEY"):
        raise RuntimeError("缺少环境变量 DEEPSEEK_API_KEY，请先在 .env 或系统环境变量里配置")

    work_dir = PROJECT_ROOT / "workspace"
    work_dir.mkdir(exist_ok=True)

    registry = RegistryImpl()
    registry.register(ReadFileTool(str(work_dir)))
    registry.register(WriteFileTool(str(work_dir)))
    registry.register(EditFileTool(str(work_dir)))
    registry.register(BashTool(str(work_dir)))

    provider = new_deepseek_provider("deepseek-chat")
    return AgentEngine(provider, registry, str(work_dir), False)


def run_terminal(eng: AgentEngine):
    """终端对话模式：循环读取输入，每句话跑一次引擎，输入 exit 退出。"""
    reporter = new_terminal_reporter()
    print("💻 终端模式已启动，输入你的问题（输入 exit 退出）")

    while True:
        try:
            prompt = input("\n👤 你: ").strip()
        except (EOFError, KeyboardInterrupt):
            # Ctrl+C / Ctrl+D / 管道读完，都优雅退出，不抛堆栈
            print()
            break

        if prompt in ("exit", "quit"):
            break
        if prompt == "":
            continue

        try:
            eng.run(prompt, reporter)   # 同一个引擎，只换了一个汇报员
        except Exception as e:
            print(f"❌ Agent 运行崩溃: {e}")
            # 出错不退出，继续下一轮


def run_feishu(eng: AgentEngine):
    """飞书模式：用 lark.ws.Client 建立长连接，start() 之后一直听消息。"""
    app_id = os.getenv("FEISHU_APP_ID")
    app_secret = os.getenv("FEISHU_APP_SECRET")
    if not app_id or not app_secret:
        raise RuntimeError("缺少 FEISHU_APP_ID / FEISHU_APP_SECRET，无法启动飞书机器人")

    bot = FeishuBot(app_id, app_secret, eng)
    bot.start()


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    mode = RUN_MODE
    if len(sys.argv) > 1 and sys.argv[1] in ("feishu", "terminal"):
        mode = sys.argv[1]
    logging.info("[Main] 运行模式: %s", mode)

    eng = build_engine()
    if mode == "terminal":
        run_terminal(eng)
    else:
        run_feishu(eng)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        # 配置缺失这类错误，给一句人话就行，不甩一屏堆栈
        print(f"\n❌ 启动失败: {e}")
        sys.exit(1)
