"""离线验证（终端模式）：不调用大模型、不消耗 token。

覆盖：
1. TerminalReporter：参数换行转义、超长截断、空内容不打印、成功/失败两种结果；
2. run_terminal：空输入跳过、exit/quit 退出、引擎出错不中断、Ctrl+D（EOFError）优雅退出；
3. RUN_MODE 默认为 "terminal"。
"""

import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

import cmd.claw.main as main_module
from internal.engine.reporter import Reporter
from internal.engine.terminal_reporter import TerminalReporter, new_terminal_reporter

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


def capture(fn, *args) -> str:
    """把函数打印的内容抓成字符串。"""
    buf = io.StringIO()
    with redirect_stdout(buf):
        fn(*args)
    return buf.getvalue()


# ---------------------------------------------------------------- 1. TerminalReporter
print("\n[1] TerminalReporter：4 个方法打印什么")
rep = TerminalReporter()
check_true("实现了 Reporter 接口", isinstance(rep, Reporter))

out = capture(rep.on_thinking)
check("on_thinking", out, "\n[🤔 思考中] 模型正在推理...\n")

out = capture(rep.on_tool_call, "read_file", '{"path": "README.md"}')
check("on_tool_call 工具名", out.splitlines()[0], "[🛠️ 调用工具] read_file")
check("on_tool_call 参数前 4 个空格", out.splitlines()[1], '    参数: {"path": "README.md"}')

args_with_newline = '{"path": "a.txt", "content": "第一行\n第二行"}'
out = capture(rep.on_tool_call, "write_file", args_with_newline)
lines = out.splitlines()
check("参数中的换行符被转义成 \\n", len(lines), 2)
check_true("打印出来的参数只占一行", "\\n" in lines[1] and "第一行" in lines[1])

long_args = '{"content": "' + "A" * 200 + '"}'
out = capture(rep.on_tool_call, "write_file", long_args)
printed = out.splitlines()[1]
check("超长参数截到 150 字 + 提示", printed, "    参数: " + long_args[:150] + "... (已截断)")

out = capture(rep.on_tool_result, "bash", "", False)
check("成功只打印成功", out, "[✅ 执行成功] bash\n")

out = capture(rep.on_tool_result, "bash", "ls: 找不到文件", True)
check("失败打印错误内容", out, "[❌ 执行失败] bash\n    错误: ls: 找不到文件\n")

out = capture(rep.on_tool_result, "bash", "", True)
check("失败但 result 为空时不打印错误行", out, "[❌ 执行失败] bash\n")

out = capture(rep.on_message, "")
check("空回复不打印", out, "")

out = capture(rep.on_message, "README.md 里写的是 hello world。")
check("正常回复", out, "\n🤖 Agent 回复:\nREADME.md 里写的是 hello world。\n\n")

check_true("new_terminal_reporter()", isinstance(new_terminal_reporter(), TerminalReporter))

# ---------------------------------------------------------------- 2. run_terminal
print("\n[2] run_terminal：对话循环")


class FakeEngine:
    def __init__(self):
        self.prompts = []
        self.reporters = []
        self.boom_on = set()

    def run(self, prompt, reporter=None):
        self.prompts.append(prompt)
        self.reporters.append(reporter)
        if prompt in self.boom_on:
            raise RuntimeError("模拟引擎崩溃")


eng = FakeEngine()
eng.boom_on = {"会崩的问题"}
with patch("builtins.input", side_effect=["你好，帮我看看 README.md", "   ", "exit"]):
    out = capture(main_module.run_terminal, eng)

check("提示语", out.splitlines()[0], "💻 终端模式已启动，输入你的问题（输入 exit 退出）")
check("空输入被跳过、exit 退出", eng.prompts, ["你好，帮我看看 README.md"])
check_true("交给引擎的是 TerminalReporter", isinstance(eng.reporters[0], TerminalReporter))

eng = FakeEngine()
eng.boom_on = {"会崩的问题"}
with patch("builtins.input", side_effect=["第一句", "会崩的问题", "第三句", "quit"]):
    out = capture(main_module.run_terminal, eng)

check("出错后继续下一轮", eng.prompts, ["第一句", "会崩的问题", "第三句"])
check_true("错误被兜底打印", "❌ Agent 运行崩溃: 模拟引擎崩溃" in out)
check("quit 也能退出（循环结束）", len(eng.prompts), 3)

eng = FakeEngine()
with patch("builtins.input", side_effect=EOFError):
    capture(main_module.run_terminal, eng)
check("Ctrl+D（EOFError）直接退出不抛异常", eng.prompts, [])

eng = FakeEngine()
with patch("builtins.input", side_effect=KeyboardInterrupt):
    capture(main_module.run_terminal, eng)
check("Ctrl+C（KeyboardInterrupt）直接退出", eng.prompts, [])

# ---------------------------------------------------------------- 3. RUN_MODE
print("\n[3] RUN_MODE")
check("RUN_MODE 为 terminal", main_module.RUN_MODE, "terminal")

print(f"\n========== 结果：{passed} 通过 / {failed} 失败 ==========")
sys.exit(1 if failed else 0)
