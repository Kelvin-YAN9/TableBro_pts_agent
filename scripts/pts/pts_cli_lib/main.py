"""
Main orchestration for PTS CLI.
"""
import sys
import argparse

from .config import PTS_API_TOKEN, LLM_API_KEY, LLM_MODEL
from .schema import load_schema
from .llm_client import LLMClient


def _check_env() -> None:
    """Check required configuration."""
    missing = []
    if not PTS_API_TOKEN:
        missing.append("pts_api_token (PTS API 令牌)")
    if not LLM_API_KEY:
        missing.append("llm_api_key (LLM API 密钥)")

    if missing:
        print("❌ 缺少必要的配置项：")
        for m in missing:
            print(f"   - {m}")
        print()
        print("请创建 pts_config.json 配置文件并填入对应值。")
        print("可参考项目中的 pts_config.example.json 模板。")
        print()
        print("配置文件查找路径（按优先级）：")
        print("  1. PTS_CONFIG 环境变量指向的文件")
        print("  2. 项目根目录下的 pts_config.json")
        print('  3. ~/.pts/config.json')
        print()
        print("也支持通过环境变量设置（将覆盖配置文件中的值）：")
        print('  export PTS_API_TOKEN="pt_你的令牌"')
        print('  export ANTHROPIC_API_KEY="sk-..."')
        sys.exit(1)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pts_cli",
        description="PTS 智能助手 — 用自然语言操作 PTS 系统",
    )
    parser.add_argument(
        "request",
        nargs="+",
        help="自然语言请求，例如: '帮我查询我的工单' 或 '帮我填写今天的工时'",
    )
    parser.add_argument(
        "--refresh-schema",
        action="store_true",
        help="强制刷新 PTS schema 缓存",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="非交互模式：自动确认写操作，适用于自动化调用场景",
    )
    return parser


def run() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    _check_env()

    user_request = " ".join(args.request)

    print("📡 正在加载 PTS Schema...")
    try:
        schema = load_schema(refresh=args.refresh_schema)
    except RuntimeError as e:
        print(f"❌ {e}")
        sys.exit(1)

    query_count = len(schema.get("queryType", {}).get("fields", []))
    mutation_count = len(schema.get("mutationType", {}).get("fields", []))
    print(f"   ✓ 已加载: {query_count} 个查询, {mutation_count} 个变更")

    print(f"🤖 正在分析你的请求... (模型: {LLM_MODEL})")
    client = LLMClient(schema, non_interactive=args.non_interactive)

    # 非交互模式：单次请求，不进入对话循环
    if args.non_interactive:
        try:
            response = client.start(user_request)
            print()
            print(response)
        except Exception as e:
            print(f"❌ 请求出错: {e}")
            sys.exit(1)
        return

    # 交互模式（默认）
    try:
        response = client.start(user_request)
    except Exception as e:
        print(f"❌ 请求出错: {e}")
        sys.exit(1)

    print()
    print(response)

    # Interactive follow-up loop — allows user to confirm mutations, ask
    # follow-up questions, or provide additional info without re-running.
    while True:
        print()
        try:
            user_input = input("💬 继续对话 (直接回车退出): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not user_input:
            break

        print()
        try:
            response = client.reply(user_input)
        except Exception as e:
            print(f"❌ 请求出错: {e}")
            break

        print(response)


if __name__ == "__main__":
    run()
