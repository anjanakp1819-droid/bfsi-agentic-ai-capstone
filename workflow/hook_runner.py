"""HookRunner — executes the ordered hook pipeline around the workflow."""
from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)

Hook = Callable[[dict[str, Any]], dict[str, Any]]


class HookRunner:
    """Runs pre-hooks before graph entry and post-hooks after graph exit.

    Hooks are plain callables: state_in → state_out (or raise HookError).
    Implemented modules are wired in Phase 6; stubs are used until then.
    """

    def __init__(
        self,
        pre_hooks:  list[Hook] | None = None,
        post_hooks: list[Hook] | None = None,
    ) -> None:
        self._pre  = pre_hooks  or []
        self._post = post_hooks or []

    def run_pre(self, state: dict[str, Any]) -> dict[str, Any]:
        for hook in self._pre:
            state = self._safe_run(hook, state, phase="pre")
        return state

    def run_post(self, state: dict[str, Any]) -> dict[str, Any]:
        for hook in self._post:
            state = self._safe_run(hook, state, phase="post")
        return state

    @staticmethod
    def _safe_run(hook: Hook, state: dict, phase: str) -> dict:
        name = getattr(hook, "__name__", repr(hook))
        try:
            result = hook(state)
            logger.debug("hook phase=%s name=%s OK", phase, name)
            return result if result is not None else state
        except Exception as exc:
            logger.error("hook phase=%s name=%s FAILED: %s", phase, name, exc)
            state.setdefault("errors", []).append(f"Hook {name}: {exc}")
            return state
