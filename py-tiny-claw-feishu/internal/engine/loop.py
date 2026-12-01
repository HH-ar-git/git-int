import logging

from internal.engine.reporter import Reporter
from internal.provider.interface import LLMProvider
from internal.schema.message import Message, ROLE_SYSTEM, ROLE_USER
from internal.tools.registry import Registry

log = logging.getLogger(__name__)

MAX_TURN = 10          # 最大轮次兜底，防止死循环
MAX_RESULT_CHARS = 200  # 发给汇报员的工具输出最多 200 字，避免刷屏


class AgentEngine:
    """引擎：只负责"干活"，汇报交给 Reporter。"""

    def __init__(self, provider: LLMProvider, registry: Registry,
                 work_dir: str, enable_thinking: bool):
        self.provider = provider
        self.registry = registry
        self.work_dir = work_dir
        self.enable_thinking = enable_thinking

    def run(self, user_prompt: str, reporter: Reporter | None = None) -> None:
        log.info("[Engine] 引擎启动，锁定工作区: %s", self.work_dir)
        log.info("[Engine] 慢思考模式: %s", self.enable_thinking)

        context_history: list[Message] = [
            Message(role=ROLE_SYSTEM, content=(
                "You are py-tiny-claw, an expert coding assistant. "
                "You have full access to tools in the workspace. "
                "Once you have obtained sufficient results from tools, "
                "directly output your final answer and stop calling any tools."
            )),
            Message(role=ROLE_USER, content=user_prompt),
        ]

        turn_count = 0
        while turn_count < MAX_TURN:
            turn_count += 1
            log.info("========== [Turn %d] 开始 ==========", turn_count)
            available_tools = self.registry.get_available_tools()

            # ============ Phase 1: 慢思考 ============
            if self.enable_thinking:
                # 有汇报员才通知
                if reporter is not None:
                    reporter.on_thinking()

                log.info("[Engine][Phase 1] 剥夺工具访问权，强制进入慢思考与规划阶段...")
                try:
                    think_resp = self.provider.generate(context_history, None)
                except Exception as e:
                    raise RuntimeError(f"Thinking 阶段生成失败: {e}") from e
                if think_resp.content != "":
                    context_history.append(think_resp)

            # ============ Phase 2: 行动 ============
            log.info("[Engine][Phase 2] 恢复工具挂载，等待模型采取行动...")
            try:
                action_resp = self.provider.generate(context_history, available_tools)
            except Exception as e:
                raise RuntimeError(f"Action 阶段生成失败: {e}") from e
            context_history.append(action_resp)

            # 模型给出了要给用户看的文字
            if action_resp.content != "" and reporter is not None:
                reporter.on_message(action_resp.content)

            # 没有工具调用 -> 任务结束
            if len(action_resp.tool_calls) == 0:
                log.info("[Engine] 模型未请求调用工具，任务宣告完成。")
                break

            # ============ Phase 3: 执行工具 ============
            log.info("[Engine] 模型请求调用 %d 个工具...", len(action_resp.tool_calls))
            for call in action_resp.tool_calls:
                log.info("  -> 🛠️ 开始执行: %s", call.name)

                # 执行前通知：工具名 + 原始参数
                if reporter is not None:
                    reporter.on_tool_call(call.name, call.arguments)

                result = self.registry.execute(call)

                # 执行后通知：输出超过 200 字先截断，避免刷屏
                display_output = result.output
                if len(display_output) > MAX_RESULT_CHARS:
                    display_output = display_output[:MAX_RESULT_CHARS] + "... (已截断)"
                if reporter is not None:
                    reporter.on_tool_result(call.name, display_output, result.is_error)

                if result.is_error:
                    log.info("  -> ❌ 工具执行报错: %s", result.content)
                else:
                    log.info("  -> ✅ 工具执行成功（返回 %d 字节）", len(result.output))

                # 写回模型的上下文
                context_history.append(Message(
                    role=ROLE_USER,
                    content=result.content,
                    tool_call_id=call.tool_call_id,
                ))
        else:
            log.warning("[Engine] ⚠️ 达到最大轮次 %d，强制终止 Agent", MAX_TURN)
