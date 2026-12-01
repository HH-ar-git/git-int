import json
import locale
import os
import shutil
import subprocess

from internal.schema.message import BaseTool, ToolDefinition

MAX_OUTPUT = 8000
TIMEOUT = 30


def build_command(cmd: str) -> list[str]:
    """Windows 上通常没有 bash.exe：
    有 Git Bash 就用 bash -c，没有就退回 PowerShell 执行同一条命令。
    """
    if os.name == "nt":
        bash_exe = shutil.which("bash")
        if bash_exe:
            return [bash_exe, "-c", cmd]
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd]
    return ["bash", "-c", cmd]


def decode_output(raw: bytes) -> str:
    """Windows 下 ipconfig / dir 这类命令输出是 GBK，按 UTF-8 解码会直接崩，
    所以按 utf-8 -> 系统默认编码 -> gbk 的顺序尝试。"""
    for enc in ("utf-8", locale.getpreferredencoding(False), "gbk"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


class BashTool(BaseTool):
    def __init__(self, work_dir: str):
        self.work_dir = work_dir

    def name(self) -> str:
        return "bash"

    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name(),
            description="在工作区执行 bash 命令，30 秒超时，输出自动截断。",
            input_schema={
                "type": "object",
                "required": ["command"],
                "properties": {
                    "command": {"type": "string", "description": "要执行的命令"},
                },
            },
        )

    def execute(self, arguments: str) -> str:
        args = json.loads(arguments)
        cmd = args["command"]

        try:
            # text=False：先拿字节，自己按正确编码解码，避免 Windows 上的解码崩溃
            p = subprocess.run(
                build_command(cmd),
                cwd=self.work_dir,
                capture_output=True,
                timeout=TIMEOUT,
            )
            out = decode_output((p.stdout or b"") + (p.stderr or b""))
            if p.returncode != 0:
                out = f"[exit {p.returncode}]\n" + out
        except FileNotFoundError as e:
            out = f"[无法执行命令: {e}]"
        except subprocess.TimeoutExpired:
            out = f"[超时: 命令超过 {TIMEOUT}s 被强制终止]"

        if not out.strip():
            out = "命令执行成功，无输出。"

        if len(out) > MAX_OUTPUT:
            out = out[:MAX_OUTPUT] + f"\n...[输出已截断，原始长度 {len(out)}]"

        return out
