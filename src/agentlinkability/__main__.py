"""提供数据检查、单次运行、双组排程和离线审计。"""

import argparse
from pathlib import Path
import sys

from .export import AuditError, audit_run, write_batch
from .inputs import DATA_DIR, InputError, load_inputs
from .offline import ScriptedOfficeProvider
from .planner import MODES, plan_batch, plan_one
from .providers import ConfigError, LiveSettings, OpenAICompatibleProvider
from .registry import TOOL_NAMES, ToolRegistry
from .runner import run_session
from .tools import OfficeTools

RUNS_DIR = DATA_DIR.parent / "runs"


def _options() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m agentlinkability", description="office-v1 轨迹采集")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", help="检查附录与本地环境")
    run = commands.add_parser("run", help="运行一个请求")
    run.add_argument("--request-id", required=True)
    run.add_argument("--mode", choices=MODES, required=True)
    batch = commands.add_parser("batch", help="按种子打乱并运行全部 24 个会话")
    batch.add_argument("--seed", type=int, default=42)
    for command in (run, batch):
        command.add_argument("--backend", choices=("offline", "live"), default="offline")
        command.add_argument("--output-root", type=Path, default=RUNS_DIR)
    audit = commands.add_parser("audit", help="检查既有产物")
    audit.add_argument("--run-dir", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _options().parse_args(argv)
    try:
        if args.command == "audit":
            counts = audit_run(args.run_dir)
            print(f"审计通过：{counts.sessions} 会话、{counts.events} 条事件、{counts.zero_calls} 次零调用")
            return 0

        # 真实模式必须主动选择并配置完整。离线模式不读取任何模型凭据。
        if args.command in ("run", "batch"):
            provider = (OpenAICompatibleProvider(LiveSettings.from_env()) if args.backend == "live"
                        else ScriptedOfficeProvider())

        inputs = load_inputs()
        fixture = (DATA_DIR / "fixtures" / "office-v1.json").read_bytes()
        environment = OfficeTools(fixture).version
        if args.command == "validate":
            print(f"输入通过：{len(inputs.profiles)} 画像、3 用户、{len(inputs.requests)} 请求、"
                  f"{len(TOOL_NAMES)} 工具、{environment}")
            return 0

        seed = args.seed if args.command == "batch" else None
        plan = (plan_batch(inputs, seed) if seed is not None
                else [plan_one(inputs, args.request_id, args.mode)])
        # 整批共用冻结的夹具字节，每个会话重新加载并重置工具对象。
        results = [(item, run_session(item, provider, ToolRegistry(OfficeTools(fixture)))) for item in plan]
        target, counts = write_batch(args.output_root.resolve(), args.backend, seed, inputs, fixture,
                                     environment, provider, results)
        print(f'{"离线脚本" if args.backend == "offline" else "真实后端"}：'
              f"{counts.sessions} 会话、{counts.events} 条事件，产物审计通过")
        print(f"输出目录：{target}")
        return 0
    except (InputError, ConfigError, AuditError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError):
        print("无法读取本地环境或写入产物，请检查项目输入与输出目录。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
