"""
PTS GraphQL API client.
"""
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import json

from .config import PTS_API_BASE_URL, PTS_API_TOKEN


def _make_request(query: str, variables: dict | None = None) -> dict:
    """Execute a GraphQL request against the PTS API."""
    body = {"query": query}
    if variables:
        body["variables"] = variables

    req = Request(
        PTS_API_BASE_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {PTS_API_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as e:
        status = e.code
        if status == 401:
            raise RuntimeError(
                "PTS API 返回 401：令牌不可用（不存在、已禁用、已过期或已删除）。"
                "请检查配置中的 pts_api_token。"
            )
        elif status == 429:
            raise RuntimeError(
                "PTS API 返回 429：请求过于频繁，请稍后再试（限速 5次/秒）。"
            )
        else:
            body = e.read().decode("utf-8")
            raise RuntimeError(f"PTS API 返回 HTTP {status}: {body}")


def execute(query: str, variables: dict | None = None) -> dict:
    """Execute a raw GraphQL query against PTS API and return data."""
    result = _make_request(query, variables)
    if "errors" in result:
        error_msgs = [err.get("message", str(err)) for err in result["errors"]]
        raise RuntimeError(f"GraphQL 错误: {'; '.join(error_msgs)}")
    return result.get("data", {})


def query(query_str: str, variables: dict | None = None) -> dict:
    """Execute a full GraphQL query string (with '{' wrapper) and return data."""
    return execute(query_str, variables)


def mutate(mutation_str: str, variables: dict | None = None) -> dict:
    """Execute a GraphQL mutation string and return data."""
    return execute(mutation_str, variables)


def introspect() -> dict:
    """Run GraphQL introspection to discover schema."""
    introspection_query = """
{
  __schema {
    queryType {
      fields {
        name
        description
        args {
          name
          type { name kind ofType { name kind } }
        }
        type { name kind ofType { name kind } }
      }
    }
    mutationType {
      fields {
        name
        description
        args {
          name
          type { name kind ofType { name kind } }
          defaultValue
        }
        type { name kind ofType { name kind } }
      }
    }
  }
}
"""
    data = execute(introspection_query)
    return data.get("__schema", {})
