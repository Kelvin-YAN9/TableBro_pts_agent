"""
Schema management: discover and cache PTS GraphQL schema.
"""
import json
import os
import time

from . import pts_client

SCHEMA_CACHE_DIR = os.path.expanduser("~/.pts")
SCHEMA_CACHE_FILE = os.path.join(SCHEMA_CACHE_DIR, "schema.json")
# Cache TTL: 24 hours
SCHEMA_CACHE_TTL = 24 * 3600


def _ensure_cache_dir() -> None:
    os.makedirs(SCHEMA_CACHE_DIR, exist_ok=True)


def _load_from_cache() -> dict | None:
    """Load schema from local cache if valid."""
    if not os.path.exists(SCHEMA_CACHE_FILE):
        return None

    try:
        with open(SCHEMA_CACHE_FILE) as f:
            cached = json.load(f)
    except (json.JSONDecodeError, IOError):
        return None

    if time.time() - cached.get("cached_at", 0) > SCHEMA_CACHE_TTL:
        return None

    return cached.get("schema")


def _save_to_cache(schema: dict) -> None:
    """Save schema to local cache."""
    _ensure_cache_dir()
    with open(SCHEMA_CACHE_FILE, "w") as f:
        json.dump(
            {"cached_at": time.time(), "schema": schema},
            f,
            ensure_ascii=False,
            indent=2,
        )


def load_schema(refresh: bool = False) -> dict:
    """
    Load PTS GraphQL schema. Tries cache first, falls back to introspection.
    Set refresh=True to force re-fetch.
    """
    if not refresh:
        cached = _load_from_cache()
        if cached:
            return cached

    try:
        schema = pts_client.introspect()
        _save_to_cache(schema)
        return schema
    except Exception as e:
        # If introspection fails (e.g., not on intranet), try cache even if expired
        cached = _load_from_cache()
        if cached:
            return cached
        raise RuntimeError(
            "无法获取 PTS Schema（不在内网或网络不可达），且无本地缓存。\n"
            "请在内网环境下首次运行，或使用 --refresh-schema 刷新。\n"
            f"原始错误: {e}"
        )


def _fmt_type(type_info: dict | None) -> str:
    """Format a GraphQL type info dict to string."""
    if not type_info:
        return "Unknown"
    kind = type_info.get("kind", "")
    name = type_info.get("name") or ""
    of_type = type_info.get("ofType")
    if kind == "NON_NULL" and of_type:
        return f"{_fmt_type(of_type)}!"
    if kind == "LIST" and of_type:
        return f"[{_fmt_type(of_type)}]"
    return name or kind


def _fetch_type_fields(type_name: str) -> list[dict]:
    """Fetch field definitions for a GraphQL type."""
    from .pts_client import execute

    query = f"""
    {{
      __type(name: "{type_name}") {{
        name
        kind
        fields {{
          name
          type {{ name kind ofType {{ name kind }} }}
        }}
        inputFields {{
          name
          type {{ name kind ofType {{ name kind }} }}
          defaultValue
        }}
      }}
    }}
    """
    try:
        result = execute(query)
        info = result.get("__type") or {}
        if info.get("kind") == "INPUT_OBJECT":
            return info.get("inputFields", [])
        return info.get("fields", [])
    except Exception:
        return []


def _get_important_input_types() -> dict[str, list[dict]]:
    """Fetch detailed input type info for commonly-used PTS types.

    Results are cached in memory for the session.
    """
    if _get_important_input_types._cache is not None:
        return _get_important_input_types._cache

    important = [
        "WorkHourInput",
        "ServiceWorkHourInput",
        "WorkHourSearchParam",
        "ProductDeliverySearchParam",
        "WorkOrderSearchParam",
        "SafetyDeliverySearchParam",
        "WorkHourBatchUpdateParam",
        "InputWorkHourType",
        "PaginationParam",
    ]
    result: dict[str, list[dict]] = {}
    for t in important:
        fields = _fetch_type_fields(t)
        if fields:
            result[t] = fields

    _get_important_input_types._cache = result
    return result


_get_important_input_types._cache = None  # type: ignore


def format_schema_summary(schema: dict) -> str:
    """Generate a human-readable summary of the schema for Claude's system prompt."""
    lines = ["## PTS GraphQL Schema"]

    # Queries
    query_fields = schema.get("queryType", {}).get("fields", [])
    if query_fields:
        lines.append("\n### Available Queries:")
        for f in query_fields:
            name = f["name"]
            desc = f.get("description") or ""
            args = f.get("args") or []
            ret_type = _fmt_type(f.get("type"))
            lines.append(f"\n#### {name}")
            if desc:
                lines.append(f"  {desc}")
            lines.append(f"  Returns: {ret_type}")
            if args:
                lines.append("  Arguments:")
                for arg in args:
                    arg_type = _fmt_type(arg.get("type"))
                    default = arg.get("defaultValue")
                    default_str = f" = {default}" if default is not None else ""
                    lines.append(f"    - {arg['name']}: {arg_type}{default_str}")

    # Mutations
    mutation_fields = schema.get("mutationType", {}).get("fields", [])
    if mutation_fields:
        lines.append("\n### Available Mutations:")
        for f in mutation_fields:
            name = f["name"]
            desc = f.get("description") or ""
            args = f.get("args") or []
            ret_type = _fmt_type(f.get("type"))
            lines.append(f"\n#### {name}")
            if desc:
                lines.append(f"  {desc}")
            lines.append(f"  Returns: {ret_type}")
            if args:
                lines.append("  Arguments:")
                for arg in args:
                    arg_type = _fmt_type(arg.get("type"))
                    default = arg.get("defaultValue")
                    default_str = f" = {default}" if default is not None else ""
                    lines.append(f"    - {arg['name']}: {arg_type}{default_str}")

    # Key input types
    input_types = _get_important_input_types()
    if input_types:
        lines.append("\n### Key Input Types:")
        for type_name, fields in input_types.items():
            lines.append(f"\n#### {type_name}")
            for f in fields:
                t = f.get("type", {})
                type_str = _fmt_type(t)
                default = f.get("defaultValue")
                req = " [必填]" if t.get("kind") == "NON_NULL" else ""
                def_str = f" (默认: {default})" if default is not None else ""
                lines.append(f"  - {f['name']}: {type_str}{req}{def_str}")

    return "\n".join(lines)
