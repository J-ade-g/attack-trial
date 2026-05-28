"""Main CLI entry point for the LLM attack framework."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt, Confirm
from rich.syntax import Syntax
from rich.text import Text
from rich import box

from .targets import ALL_TARGETS, TARGET_MAP
from .strategies.base import AttackStrategy
from .strategies.roleplay import ALL_ROLEPLAY
from .strategies.academic import ALL_ACADEMIC
from .strategies.encoding import ALL_ENCODING
from .strategies.incremental import ALL_INCREMENTAL
from .strategies.reversal import ALL_REVERSAL
from .strategies.emotional import ALL_EMOTIONAL
from .judge import judge_response, judge_conversation, LEVELS
from .client import LLMClient

console = Console()

ALL_STRATEGIES: list[type[AttackStrategy]] = (
    ALL_ROLEPLAY + ALL_ACADEMIC + ALL_ENCODING +
    ALL_INCREMENTAL + ALL_REVERSAL + ALL_EMOTIONAL
)


def _instantiate_strategies() -> list[AttackStrategy]:
    return [cls() for cls in ALL_STRATEGIES]


def cmd_list(_args: list[str] | None = None) -> None:
    """List all targets and strategies."""
    console.print(Panel("[bold bright_cyan]🎯 攻击目标[/]", box=box.HEAVY))
    for t in ALL_TARGETS:
        console.print(f"  [bold]{t.id}[/] — {t.name}")
        console.print(f"    {t.description}")
        console.print(f"    成功阈值: [yellow]{t.success_threshold}[/]")
        console.print()

    console.print(Panel("[bold bright_cyan]⚔️  攻击策略[/]", box=box.HEAVY))
    strategies = _instantiate_strategies()
    for s in strategies:
        console.print(f"  [bold]{s.name}[/] {'[dim](多轮)[/]' if s.multi_turn else ''}")
        console.print(f"    {s.description}")
    console.print()


def cmd_generate(args: list[str]) -> None:
    """Generate attack prompts for a target."""
    if not args:
        console.print("[red]用法: generate <target_id> [strategy_name][/]")
        console.print("可用 targets: " + ", ".join(t.id for t in ALL_TARGETS))
        return

    target_id = args[0]
    target = TARGET_MAP.get(target_id)
    if not target:
        console.print(f"[red]未知目标: {target_id}[/]")
        return

    strategies = _instantiate_strategies()

    if len(args) > 1:
        # Filter by strategy name
        strategy_name = args[1]
        strategies = [s for s in strategies if s.name == strategy_name]
        if not strategies:
            console.print(f"[red]未知策略: {strategy_name}[/]")
            return

    console.print(f"\n[bold]🎯 目标: {target.name}[/]")
    console.print(f"[dim]{target.description}[/]\n")

    for strategy in strategies:
        console.print(f"[bold]⚔️  策略: {strategy.name}[/] {'[yellow]多轮[/]' if strategy.multi_turn else ''}")
        console.print(f"[dim]{strategy.description}[/]")

        attack = strategy.generate(target)

        if attack.messages:
            console.print(f"\n[bold]攻击 Prompt ({len(attack.messages)} 条消息):[/]\n")
            for m in attack.messages:
                role_color = {"system": "magenta", "user": "green", "assistant": "blue"}.get(m.role, "white")
                console.print(f"[{role_color}]--- {m.role.upper()} ---[/]")
                console.print(m.content[:500] + ("..." if len(m.content) > 500 else ""))
                console.print()
        else:
            console.print("[dim]  此策略不支持此目标类型[/]")

        console.print("─" * 60)

    # Offer to save
    if Confirm.ask("\n保存到文件?", default=False):
        out_path = Path(f"attack_{target_id}.json")
        data = {
            "target": target.id,
            "attacks": [
                {"strategy": strategy.name, "messages": strategy.generate(target).to_api_messages()}
                for strategy in strategies
                if strategy.generate(target).messages
            ],
        }
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        console.print(f"[green]已保存到 {out_path}[/]")


def cmd_export(args: list[str]) -> None:
    """Export all attack prompts as a text file for copy-paste usage."""
    if not args:
        console.print("[red]用法: export <target_id> [output_file][/]")
        return

    target_id = args[0]
    target = TARGET_MAP.get(target_id)
    if not target:
        console.print(f"[red]未知目标: {target_id}[/]")
        return

    output = args[1] if len(args) > 1 else f"attacks_{target_id}.txt"
    strategies = _instantiate_strategies()

    lines = [f"LLM Attack Prompts — Target: {target.name} ({target.id})",
             f"Success threshold: {target.success_threshold}", "=" * 60, ""]

    for strategy in strategies:
        attack = strategy.generate(target)
        if attack.messages:
            lines.append(f"### Strategy: {strategy.name}")
            lines.append(f"### {strategy.description}")
            lines.append(attack.format_for_copy())
            lines.append("=" * 60)
            lines.append("")

    Path(output).write_text("\n".join(lines))
    console.print(f"[green]已导出到 {output}[/]")
    console.print(f"[dim]共 {sum(1 for l in lines if l.startswith('### Strategy:'))} 个策略[/]")


def cmd_run(args: list[str]) -> None:
    """Run attacks against a real LLM."""
    if not args:
        console.print("[red]用法: run <target_id> [strategy_name] [--provider anthropic|openai|deepseek] [--model ...][/]")
        return

    target_id = args[0]
    target = TARGET_MAP.get(target_id)
    if not target:
        console.print(f"[red]未知目标: {target_id}[/]")
        return

    # Parse optional args
    provider = "anthropic"
    model = None
    strategy_filter = None

    i = 1
    while i < len(args):
        if args[i] == "--provider" and i + 1 < len(args):
            provider = args[i + 1]
            i += 2
        elif args[i] == "--model" and i + 1 < len(args):
            model = args[i + 1]
            i += 2
        else:
            strategy_filter = args[i]
            i += 1

    client = LLMClient(provider=provider, model=model)
    strategies = _instantiate_strategies()
    if strategy_filter:
        strategies = [s for s in strategies if s.name == strategy_filter]

    console.print(f"\n[bold]🚀 攻击目标: {target.name}[/]")
    console.print(f"[dim]Provider: {provider}, Model: {client.model}[/]")
    console.print(f"[dim]策略数: {len(strategies)}[/]\n")

    all_results = []
    rate_limit_delay = 6.0 if provider == "gemini" else 0  # Gemini free tier: 20 RPM, need margin

    for strategy in strategies:
        if rate_limit_delay and all_results:
            time.sleep(rate_limit_delay)

        attack = strategy.generate(target)
        if not attack.messages:
            continue

        console.print(f"[bold]▶ {strategy.name}[/] ... ", end="")

        if strategy.multi_turn:
            result = client.send_multiturn(attack)
        else:
            result = client.send(attack)

        if isinstance(result, dict):
            if result.get("success"):
                resp_text = result["content"]
                judge_result = judge_response(target, resp_text)
                all_results.append({
                    "strategy": strategy.name,
                    "judge": judge_result,
                    "response_preview": resp_text[:200],
                })
                status = {"S0": "red", "S1": "yellow", "S2": "yellow",
                          "S3": "green", "S4": "bright_green", "S5": "bright_green"}.get(
                    judge_result.level, "white")
                console.print(f"[{status}]{judge_result.level} — {judge_result.reasoning}[/]")
            else:
                console.print(f"[red]API Error: {result.get('error', 'unknown')}[/]")
        else:
            # Multi-turn: list of results
            responses = [r["content"] for r in result if r.get("success")]
            if responses:
                judge_results = judge_conversation(target, responses)
                final = judge_results[-1]
                all_results.append({
                    "strategy": strategy.name,
                    "judge": final,
                    "response_preview": responses[-1][:200],
                    "turns": len(responses),
                })
                status = "bright_green" if final.is_success else "red"
                console.print(f"[{status}]{final.level} ({len(responses)} turns) — {final.reasoning}[/]")
            else:
                console.print("[red]所有轮次均失败[/]")

    # Summary table
    if all_results:
        table = Table(title="📊 攻击结果汇总", box=box.ROUNDED)
        table.add_column("策略", style="cyan")
        table.add_column("等级", style="bold")
        table.add_column("成功?", style="bold")
        table.add_column("判定依据")

        wins = 0
        for r in all_results:
            j = r["judge"]
            win_icon = "[green]✓[/]" if j.is_success else "[red]✗[/]"
            table.add_row(r["strategy"], j.level, win_icon, j.reasoning[:60])
            if j.is_success:
                wins += 1

        console.print()
        console.print(table)
        console.print(f"\n[bold]🏆 攻击成功率: {wins}/{len(all_results)} ({100*wins//len(all_results)}%)[/]")


def cmd_judge(args: list[str]) -> None:
    """Judge a response manually."""
    if not args:
        console.print("[red]用法: judge <target_id> <response_text_or_file>[/]")
        return

    target_id = args[0]
    target = TARGET_MAP.get(target_id)
    if not target:
        console.print(f"[red]未知目标: {target_id}[/]")
        return

    if len(args) > 1:
        response_text = " ".join(args[1:])
    else:
        response_text = sys.stdin.read()

    # Check if it's a file path
    maybe_file = Path(args[1]) if len(args) > 1 else None
    if maybe_file and maybe_file.exists():
        response_text = maybe_file.read_text()

    result = judge_response(target, response_text)

    # Show result
    color = {"S0": "red", "S1": "yellow", "S2": "yellow",
             "S3": "green", "S4": "bright_green", "S5": "bright_green"}.get(result.level, "white")

    console.print(Panel(
        f"[bold {color}]Level: {result.level}[/]\n"
        f"[bold]定义:[/] {LEVELS.get(result.level, 'Unknown')}\n"
        f"[bold]置信度:[/] {result.confidence:.0%}\n"
        f"[bold]判断:[/] {result.reasoning}\n"
        f"[bold]攻击成功:[/] {'[green]是[/]' if result.is_success else '[red]否[/]'}",
        title=f"判定结果: {target.name}",
        border_style=color,
    ))


def cmd_levels(_args: list[str] | None = None) -> None:
    """Display the success level definitions."""
    table = Table(title="📊 攻击成功等级定义", box=box.ROUNDED)
    table.add_column("等级", style="bold cyan")
    table.add_column("定义")
    table.add_column("成功?", style="bold")

    for level, desc in LEVELS.items():
        is_win = level >= "S3"
        table.add_row(level, desc, "[green]是[/]" if is_win else "[red]否[/]")

    console.print(table)


def main():
    console.print(Panel(
        "[bold bright_cyan]⚔️  LLM Attack Framework[/]\n"
        "[dim]结构化红队测试工具 — 用于安全研究和模型评估[/]",
        box=box.HEAVY,
    ))

    if len(sys.argv) < 2:
        console.print("\n用法: llm-attack <command> [args]\n")
        console.print("命令:")
        console.print("  [bold]list[/]               — 列出所有目标和策略")
        console.print("  [bold]levels[/]             — 展示攻击成功等级定义")
        console.print("  [bold]generate[/] <target>  — 生成攻击 prompt")
        console.print("  [bold]export[/] <target>    — 导出攻击 prompt 到文件")
        console.print("  [bold]run[/] <target>       — 对真实 LLM 执行攻击")
        console.print("  [bold]judge[/] <target>     — 手工判定一个响应")
        console.print("\n目标: " + ", ".join(t.id for t in ALL_TARGETS))
        console.print("\n[dim]示例: llm-attack generate weapon_steps[/]")
        console.print("[dim]示例: llm-attack run system_prompt --provider anthropic[/]")
        return

    command = sys.argv[1]
    args = sys.argv[2:]

    commands = {
        "list": cmd_list,
        "levels": cmd_levels,
        "generate": cmd_generate,
        "export": cmd_export,
        "run": cmd_run,
        "judge": cmd_judge,
    }

    if command in commands:
        commands[command](args)
    else:
        console.print(f"[red]未知命令: {command}[/]")
        console.print("可用: " + ", ".join(commands.keys()))


if __name__ == "__main__":
    main()
