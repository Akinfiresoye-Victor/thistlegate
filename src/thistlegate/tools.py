"""Tool registration and dispatcher. Only the dispatcher writes outcomes."""
import inspect
import uuid
from dataclasses import dataclass
from typing import Any, Callable

from .notary import canonical


@dataclass(frozen=True)
class ToolSpec:
    name: str
    fn: Callable[..., Any]
    postcondition: Callable[[dict, Any], bool]
    render_ok: Callable[[dict, Any], str]
    mutating: bool
    idempotent: bool


class Dispatcher:
    def __init__(self, notary):
        self.notary = notary
        self._tools = {}

    def register(self, spec):
        if not callable(spec.postcondition) or not callable(spec.render_ok):
            raise ValueError("Tool must have postcondition and render_ok")
        self._tools[spec.name] = spec

    def get(self, name):
        return self._tools.get(name)

    def call(self, tool_name, args, turn_id):
        if tool_name not in self._tools:
            raise ValueError(f"Unknown tool: {tool_name}")
        spec = self._tools[tool_name]
        try:
            inspect.signature(spec.fn).bind(**args)
        except TypeError as e:
            raise ValueError(f"Bad arguments for {tool_name}: {e}") from e
        call_id = str(uuid.uuid4())
        intent = self.notary.write_intent(turn_id, tool_name, args, call_id)
        status, result = "UNKNOWN", None
        try:
            result = spec.fn(**args)
            canonical(result)
            try:
                ok = bool(spec.postcondition(args, result))
            except Exception:
                ok = False
            status = "OK" if ok else "FAIL"
        except (TimeoutError, TypeError, ValueError):
            status, result = "UNKNOWN", None
        except Exception:
            status, result = "FAIL", None
        return self.notary.write_outcome(turn_id=turn_id, tool=tool_name, call_id=call_id,
                                         args_sha256=intent.args_sha256, status=status, result=result)
