"""提供数据检查、单次运行、双组排程和离线审计。"""

import argparse
from pathlib import Path
import sys

from .checkpoint import CheckpointError, open_checkpoint, run_checkpointed_batch
from .export import AuditError, audit_run, write_batch
from .inputs import DATA_DIR, TASKS, InputError
from .environments import (COMPLEX_TASKS, ENVIRONMENTS, OFFICE, VERSION, environment_fixture,
                           environment_inputs, environment_specs, make_registry)
from .offline import ScriptedComplexProvider, ScriptedOfficeProvider
from .planner import MODES, plan_one
from .providers import ConfigError, LiveSettings, OpenAICompatibleProvider, Provider
from .runner import run_session

RUNS_DIR = DATA_DIR.parent / "runs"


def _options() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m agentlinkability", description="office-v1 轨迹采集")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="检查附录与本地环境")
    run = commands.add_parser("run", help="运行一个请求")
    run.add_argument("--request-id", required=True)
    run.add_argument("--mode", choices=MODES, required=True)
    batch = commands.add_parser("batch", help="按种子打乱并运行全部 24 个会话")
    batch.add_argument("--seed", type=int, help="新批次默认使用 42")
    batch.add_argument("--task", choices=(*TASKS, *COMPLEX_TASKS), help="只运行指定任务")
    batch.add_argument("--repeats", type=int, help="每个请求和模式的重复次数，默认 1")
    batch.add_argument("--resume", metavar="BATCH_ID", help="从私有检查点续跑同一批次")
    for command in (run, batch):
        command.add_argument("--backend", choices=("offline", "live"), help="新运行默认使用 offline")
        command.add_argument("--output-root", type=Path, default=RUNS_DIR)
    for command in (validate, run, batch):
        command.add_argument("--environment", choices=ENVIRONMENTS, help="默认 office-v1；续跑沿用原环境")
    audit = commands.add_parser("audit", help="检查既有产物")
    audit.add_argument("--run-dir", type=Path, required=True)
    return parser


def _provider(backend: str) -> Provider:
    # 离线模式不读取凭据，真实模式缺配置时直接拒绝执行。
    if backend == "live":
        return OpenAICompatibleProvider(LiveSettings.from_env())
    return ScriptedOfficeProvider()


def _select_provider(backend: str, environment: str) -> Provider:
    if backend == "offline" and environment == VERSION:
        return ScriptedComplexProvider()
    return _provider(backend)


def _batch(args):
    output = args.output_root.resolve()
    backend = args.backend or "offline"
    seed = 42 if args.seed is None else args.seed
    task = args.task
    repeats = 1 if args.repeats is None else args.repeats
    if repeats < 1:
        raise InputError("重复次数必须为正整数")
    environment = args.environment or OFFICE
    provider = _select_provider(backend, environment) if args.resume is None else None
    with open_checkpoint(output, args.resume) as checkpoint:
        if args.resume is not None:
            frozen = checkpoint.settings()["settings"]
            if ((args.backend is not None and args.backend != frozen["backend"])
                or (args.seed is not None and args.seed != frozen["seed"])):
                raise CheckpointError("续跑配置与原批次不一致（后端或种子）")
            backend, seed = frozen["backend"], frozen["seed"]
            environment = frozen["environment"]
            if args.environment is not None and args.environment != environment:
                raise CheckpointError("续跑环境与检查点不一致")
            # 旧批次没有选择字段，仍按全任务、一次重复读取。
            task, repeats = frozen.get("task"), frozen.get("repeats", 1)
            if ((args.task is not None and args.task != task)
                or (args.repeats is not None and args.repeats != repeats)):
                raise CheckpointError("续跑配置与原批次不一致（任务或重复次数）")
            provider = _select_provider(backend, environment)
        inputs = environment_inputs(environment)
        fixture = environment_fixture(environment, DATA_DIR)
        target, counts = run_checkpointed_batch(checkpoint, output, backend, seed, inputs,
                                                fixture, environment, provider, task=task, repeats=repeats)
    return target, counts, backend


def main(argv: list[str] | None = None) -> int:
    args = _options().parse_args(argv)
    try:
        if args.command == "audit":
            counts = audit_run(args.run_dir)
            print(f"审计通过：{counts.sessions} 会话、{counts.events} 条事件、{counts.zero_calls} 次零调用")
            return 0

        if args.command == "batch":
            target, counts, backend = _batch(args)
        else:
            environment = args.environment or OFFICE
            inputs = environment_inputs(environment)
            fixture = environment_fixture(environment, DATA_DIR)
            registry = make_registry(environment, fixture)
            if args.command == "validate":
                print(f"输入通过：{len(inputs.profiles)} 画像、3 用户、{len(inputs.requests)} 请求、"
                      f"{len(environment_specs(environment))} 工具、{environment}")
                return 0
            backend = args.backend or "offline"
            provider = _select_provider(backend, environment)
            item = plan_one(inputs, args.request_id, args.mode)
            result = run_session(item, provider, registry)
            target, counts = write_batch(args.output_root.resolve(), backend, None, inputs, fixture,
                                         environment, provider, [(item, result)])
        print(f'{"离线脚本" if backend == "offline" else "真实后端"}：'
              f"{counts.sessions} 会话、{counts.events} 条事件，产物审计通过")
        print(f"输出目录：{target}")
        return 0
    except KeyboardInterrupt:
        message = ("批次已中断，可用上方打印的编号续跑。" if args.command == "batch"
                   else "命令已中断。")
        print(message, file=sys.stderr)
        return 130
    except (InputError, ConfigError, AuditError, CheckpointError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError):
        print("无法读取本地环境或写入产物，请检查项目输入与输出目录。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
