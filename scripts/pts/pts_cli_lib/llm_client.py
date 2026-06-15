"""
LLM client: communicates with Anthropic-compatible API to parse natural language
and call PTS GraphQL operations via tool use (function calling).

Supports any Anthropic-compatible API endpoint, including company proxies.
"""
import json
import ssl
import urllib.request
import urllib.error

from .config import LLM_MODEL, LLM_API_KEY, LLM_BASE_URL


TOOL_DEFINITIONS = [
    {
        "name": "pts_graphql",
        "description": (
            "Execute a GraphQL operation against the PTS (Project Tracking System) API. "
            "This can be either a query (to read data) or a mutation (to modify data). "
            "Provide the complete GraphQL operation string including query/mutation keyword, "
            "and optionally variables as a JSON object."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "graphql": {
                    "type": "string",
                    "description": (
                        "The complete GraphQL operation. Use 'query { ... }' for reads "
                        "and 'mutation { ... }' for writes. Include all fields you need "
                        "in the return data."
                    ),
                },
                "variables": {
                    "type": "object",
                    "description": (
                        "Optional JSON object with variable values referenced in the query."
                    ),
                },
            },
            "required": ["graphql"],
        },
    }
]

SYSTEM_PROMPT_TEMPLATE = """你是一个 PTS（项目跟踪系统）助手。用户会用自然语言描述他们想做的事情，你需要将其转换为 PTS GraphQL API 操作。

## 工作流程

1. 分析用户意图：是要查询数据还是修改数据？
2. 调用 `pts_graphql` tool 执行对应的 GraphQL 操作
3. 如果需要多步操作（先查询再修改），分步调用
4. 最后基于返回结果，用自然语言回复用户

## 重要注意事项

- 查询数据：使用 `query { ... }` 语法
- 修改数据：使用 `mutation { ... }` 语法
- 分页参数：PaginationParam 包含 `skip` 和 `limit`，默认 skip=0, limit=20
- 搜索参数：使用对应类型的 SearchParam，如 WorkOrderSearchParam、ProductDeliverySearchParam
- 工时相关字段：estimated_work_hour（预估工时）、actual_work_hour（实际工时）
- 工时填写前：先查询对应 item 的 ID，再用 mutation 更新
{confirmation_rule}

## Schema 说明

- 参数类型后带 `!` 表示该参数是必填的（如 `search: WorkHourSearchParam!`）
- 如果必填参数暂时不确定填什么，传空对象 `{}` 试试
- 如果返回字段错误，根据提示修正字段名（如提示 "Did you mean xxx?"）
- 如果不清楚某个类型的可用字段，用 introspection 先查：`{ __type(name: "TypeName") { fields { name } } }`

{schema_section}"""

CONFIRMATION_RULE_INTERACTIVE = "- 执行 mutation 前：务必向用户确认操作内容，避免误操作"

CONFIRMATION_RULE_NON_INTERACTIVE = (
    "- 执行 mutation 前：先简要列出要执行的操作内容，然后直接执行，无需等待用户确认。"
    " 在最终回复开头用 '✅' 标记已完成的操作。"
)


_LLM_SCHEMA_PLACEHOLDER = "{schema_section}"


def _build_system_prompt(schema: dict, non_interactive: bool = False) -> str:
    """Build system prompt with schema summary and interaction mode."""
    from .schema import format_schema_summary

    confirmation_rule = (
        CONFIRMATION_RULE_NON_INTERACTIVE
        if non_interactive
        else CONFIRMATION_RULE_INTERACTIVE
    )
    return SYSTEM_PROMPT_TEMPLATE.replace(
        _LLM_SCHEMA_PLACEHOLDER, format_schema_summary(schema)
    ).replace("{confirmation_rule}", confirmation_rule)


def _call_llm_api(
    messages: list[dict],
    system: str,
    tools: list[dict] | None = None,
) -> dict:
    """Call the Anthropic-compatible Messages API.

    Uses raw HTTP to maximize compatibility with API proxies.
    """
    base_url = LLM_BASE_URL.rstrip("/")
    url = f"{base_url}/v1/messages"

    body = {
        "model": LLM_MODEL,
        "max_tokens": 4096,
        "system": system,
        "messages": messages,
    }
    if tools:
        body["tools"] = tools

    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "x-api-key": LLM_API_KEY,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        raise RuntimeError(f"LLM API 返回 HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"无法连接 LLM API ({LLM_BASE_URL}): {e.reason}")


def _extract_content(response: dict) -> list[dict]:
    """Extract content blocks from an Anthropic-format response."""
    content = response.get("content", [])

    # Handle DeepSeek-style responses with "thinking" blocks
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except json.JSONDecodeError:
            return [{"type": "text", "text": content}]

    if not isinstance(content, list):
        content = []

    # Filter out "thinking" blocks (DeepSeek reasoning content)
    filtered = [
        b for b in content
        if not (isinstance(b, dict) and b.get("type") == "thinking")
    ]

    return filtered


class LLMClient:
    """Communicates with LLM via Anthropic-compatible API."""

    def __init__(self, schema: dict, non_interactive: bool = False):
        self.schema = schema
        self.system_prompt = _build_system_prompt(schema, non_interactive)
        self.messages: list[dict] = []

    def _execute_tool(self, tool_name: str, tool_input: dict) -> dict:
        """Execute a PTS GraphQL operation."""
        from .pts_client import execute

        graphql_str = tool_input["graphql"]
        variables = tool_input.get("variables")
        if variables and isinstance(variables, str):
            variables = json.loads(variables)
        return execute(graphql_str, variables)

    def _run_tool_loop(self) -> str:
        """Process current self.messages, handle tool calls, return final text."""
        max_rounds = 50
        for _ in range(max_rounds):
            response = _call_llm_api(
                messages=self.messages,
                system=self.system_prompt,
                tools=TOOL_DEFINITIONS,
            )

            content = _extract_content(response)
            stop_reason = response.get("stop_reason", "")

            tool_use_blocks = [
                b for b in content if b.get("type") == "tool_use"
            ]

            if not tool_use_blocks or stop_reason != "tool_use":
                text_blocks = [
                    b.get("text", "") for b in content if b.get("type") == "text"
                ]
                return "\n".join(text_blocks)

            # Process tool calls
            assistant_content = content
            tool_results = []

            for block in tool_use_blocks:
                tool_name = block["name"]
                tool_input = block.get("input", {})
                tool_id = block.get("id", "")

                try:
                    result = self._execute_tool(tool_name, tool_input)
                    result_str = json.dumps(
                        result, ensure_ascii=False, indent=2
                    )
                except Exception as e:
                    result_str = f"错误: {e}"

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_id,
                    "content": result_str,
                })

            self.messages.append({"role": "assistant", "content": assistant_content})
            self.messages.append({"role": "user", "content": tool_results})

        return "⚠️ 达到最大工具调用轮数，请简化你的请求。"

    def start(self, user_message: str) -> str:
        """Start a new conversation and return the LLM's response."""
        self.messages = [{"role": "user", "content": user_message}]
        return self._run_tool_loop()

    def reply(self, user_message: str) -> str:
        """Continue the conversation with a follow-up message."""
        self.messages.append({"role": "user", "content": user_message})
        return self._run_tool_loop()
