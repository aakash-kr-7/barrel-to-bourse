"""Provider tool declarations and strict dispatch for interactive analysis."""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable
from typing import Any, Literal, get_args, get_origin, get_type_hints

from crn.interactive import tools
from crn.interactive.data_access import FREQUENCIES, get_data, parse_date

TOOL_MAP: dict[str, Callable[..., tools.Result]] = {
    function.__name__: function
    for function in (
        get_data,
        tools.get_market_snapshot,
        tools.run_correlation,
        tools.run_correlation_matrix,
        tools.run_rolling_correlation,
        tools.run_lead_lag,
        tools.run_regression,
        tools.run_regime_comparison,
        tools.run_hedge_comparison,
        tools.search_events,
    )
}

_DESCRIPTIONS = {
    "start_date": "Inclusive start date in YYYY-MM-DD format.",
    "end_date": "Inclusive end date in YYYY-MM-DD format.",
    "x": "First return series, e.g. brent_usd or r_brent_usd.",
    "y": "Second return series, e.g. n500_tri or r_n500_tri.",
    "target": "Dependent return series, e.g. n500_tri.",
    "predictors": "Distinct explanatory return series, e.g. brent_usd and usdinr.",
    "series_list": "Distinct return series for the matrix.",
    "controls": "Partial-correlation controls, e.g. r_usd_broad.",
    "columns": "Exact panel column names. Date is always included.",
    "window": "Number of complete periods in a rolling correlation.",
    "use_history": "Use earlier observations to warm up windows that end inside the date range.",
    "rolling_window": "Number of complete observations in a rolling regression.",
    "max_lag": "Largest absolute lag, in complete common-session observations.",
    "include_band": "Calculate the family-wise 95% bootstrap null band.",
    "include_provenance": "Include available source-row columns.",
}
_BOUNDS = {"window": 4, "rolling_window": 4, "max_lag": 0}
_TYPES = {str: "string", int: "integer", bool: "boolean", list: "array"}
_JSON_TYPES = {label: kind for kind, label in _TYPES.items()}


def _property(annotation: Any, field: str) -> tools.Result:
    options = get_args(annotation)
    nullable = type(None) in options
    if nullable:
        annotation = next(option for option in options if option is not type(None))
    origin = get_origin(annotation)
    if origin is Literal:
        schema: tools.Result = {"type": "string", "enum": list(get_args(annotation))}
    elif origin is list:
        schema = {"type": "array", "items": {"type": "string"}}
    else:
        schema = {"type": _TYPES[annotation]}
    if field == "freq":
        schema["enum"] = list(FREQUENCIES)
    if field in _BOUNDS:
        schema["minimum"] = _BOUNDS[field]
    if field in {"series_list", "predictors"}:
        schema["minItems"] = 2 if field == "series_list" else 1
    if nullable:
        schema = {"anyOf": [schema, {"type": "null"}]}
    if field in _DESCRIPTIONS:
        schema["description"] = _DESCRIPTIONS[field]
    return schema


def _schema(function: Callable[..., tools.Result]) -> tools.Result:
    signature = inspect.signature(function)
    hints = get_type_hints(function)
    return {
        "name": function.__name__,
        "description": inspect.getdoc(function),
        "parameters": {
            "type": "object",
            "properties": {name: _property(hints[name], name) for name in signature.parameters},
            "required": [name for name, p in signature.parameters.items() if p.default is p.empty],
            "additionalProperties": False,
        },
    }


TOOL_SCHEMAS = [_schema(function) for function in TOOL_MAP.values()]
OPENAI_TOOLS = [
    {"type": "function", "function": {**schema, "strict": False}} for schema in TOOL_SCHEMAS
]
OPENAI_RESPONSES_TOOLS = [
    {"type": "function", **schema, "strict": False} for schema in TOOL_SCHEMAS
]
GEMINI_TOOLS = [
    {
        "function_declarations": [
            {
                "name": schema["name"],
                "description": schema["description"],
                "parameters_json_schema": {
                    key: value
                    for key, value in schema["parameters"].items()
                    if key != "additionalProperties"
                },
            }
            for schema in TOOL_SCHEMAS
        ],
    }
]
_PARAMETERS = {schema["name"]: schema["parameters"] for schema in TOOL_SCHEMAS}


def _validate(field: str, value: Any, schema: tools.Result) -> None:
    if "anyOf" in schema:
        if value is None:
            return
        schema = schema["anyOf"][0]
    kind = schema["type"]
    if type(value) is not _JSON_TYPES[kind]:
        raise ValueError(f"{field} must be a JSON {kind}.")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{field} must be one of {', '.join(schema['enum'])}.")
    if "minimum" in schema and value < schema["minimum"]:
        raise ValueError(f"{field} must be at least {schema['minimum']}.")
    if isinstance(value, str) and field.endswith("_date"):
        parse_date(value, field)
    elif isinstance(value, str) and not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")
    if isinstance(value, list):
        minimum = schema.get("minItems", 0)
        if len(value) < minimum:
            raise ValueError(f"{field} must contain at least {minimum} items.")
        for index, item in enumerate(value):
            _validate(f"{field}[{index}]", item, schema["items"])
        if len(set(value)) != len(value):
            raise ValueError(f"{field} must contain distinct names.")


def _truncate(value: Any, limit: int, path: str, omitted: dict[str, int]) -> Any:
    if isinstance(value, list):
        entries = list(enumerate(value))
        if len(entries) > limit:
            omitted[path] = len(entries) - limit
            leading = limit // 2
            entries = entries[:leading] + entries[-(limit - leading) :]
        return [_truncate(item, limit, f"{path}[{index}]", omitted) for index, item in entries]
    if isinstance(value, dict):
        return {
            key: _truncate(item, limit, f"{path}.{key}", omitted) for key, item in value.items()
        }
    return value


def _error(code: str, message: str) -> tools.Result:
    return {
        "status": "error",
        "summary": message,
        "data": None,
        "stats": {},
        "warnings": [],
        "error": {"code": code, "message": message},
    }


def compact_result(result: tools.Result, max_items: int = 40) -> tools.Result:
    """Make a bounded copy for the model while preserving full chart results locally."""
    if type(max_items) is not int or max_items < 1:
        raise ValueError("max_items must be a positive integer.")
    omitted: dict[str, int] = {}
    compact: tools.Result = _truncate(result, max_items, "$", omitted)
    if omitted:
        compact["truncation"] = {"omitted_items": omitted, "sample": "first_and_last"}
    return compact


def execute_tool(name: str, arguments: object, *, max_items: int | None = 40) -> tools.Result:
    """Dispatch a JSON object or its encoded form. Use max_items=None for full UI results."""
    if not isinstance(name, str) or name not in TOOL_MAP:
        return _error("unknown_tool", f"Unknown tool {name!r}. Choose from {', '.join(TOOL_MAP)}.")
    if max_items is not None and (type(max_items) is not int or max_items < 1):
        return _error("invalid_arguments", "max_items must be a positive integer or None.")
    try:
        if isinstance(arguments, str):
            arguments = json.loads(arguments)
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object.")
        params = _PARAMETERS[name]
        fields = params["properties"]
        unknown = arguments.keys() - fields.keys()
        if unknown:
            raise ValueError(f"Unexpected arguments: {', '.join(sorted(map(repr, unknown)))}.")
        missing = set(params["required"]) - arguments.keys()
        if missing:
            raise ValueError(f"Missing required arguments: {', '.join(sorted(missing))}.")
        for key, value in arguments.items():
            _validate(key, value, fields[key])
        result = TOOL_MAP[name](**arguments)
    except ValueError as exc:
        return _error("invalid_arguments", str(exc))
    except FileNotFoundError as exc:
        return _error("data_unavailable", str(exc))

    return compact_result(result, max_items) if max_items is not None else result
