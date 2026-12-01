"""Minimal LangGraph-compatible state graph.

Keeps the Week-4 node layout without installing LangGraph on the Mac.
Replace with `langgraph.graph.StateGraph` later if desired.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import MISSING, dataclass, fields, is_dataclass, replace
from typing import Any, Callable


START = "__start__"
END = "__end__"


@dataclass
class _Node:
    name: str
    fn: Callable[[Any], dict[str, Any] | Any]


class StateGraph:
    def __init__(self, state_cls: type) -> None:
        if not is_dataclass(state_cls):
            raise TypeError("state_cls must be a dataclass")
        self.state_cls = state_cls
        self._nodes: dict[str, _Node] = {}
        self._edges: dict[str, str] = {}
        self._conditional: dict[str, tuple[Callable[[Any], str], dict[str, str]]] = {}
        self._entry: str | None = None

    def add_node(self, name: str, fn: Callable[[Any], dict[str, Any] | Any]) -> None:
        self._nodes[name] = _Node(name=name, fn=fn)

    def add_edge(self, source: str, target: str) -> None:
        self._edges[source] = target

    def add_conditional_edges(
        self,
        source: str,
        router: Callable[[Any], str],
        mapping: dict[str, str],
    ) -> None:
        self._conditional[source] = (router, mapping)

    def set_entry_point(self, name: str) -> None:
        self._entry = name

    def compile(self) -> "CompiledGraph":
        if not self._entry:
            raise RuntimeError("entry point is required")
        return CompiledGraph(self)


class CompiledGraph:
    def __init__(self, graph: StateGraph) -> None:
        self.graph = graph

    def invoke(self, payload: dict[str, Any]) -> Any:
        values: dict[str, Any] = {}
        for field in fields(self.graph.state_cls):
            if field.name in payload:
                values[field.name] = payload[field.name]
            elif field.default is not MISSING:
                values[field.name] = field.default
            elif field.default_factory is not MISSING:  # type: ignore[misc]
                values[field.name] = field.default_factory()  # type: ignore[misc]
            else:
                values[field.name] = None
        state = self.graph.state_cls(**values)
        current = self.graph._entry
        visited = 0
        while current and current != END:
            visited += 1
            if visited > 50:
                raise RuntimeError("graph exceeded step budget")
            node = self.graph._nodes[current]
            update = node.fn(state)
            if isinstance(update, dict):
                state = replace(
                    state,
                    **{key: value for key, value in update.items() if hasattr(state, key)},
                )
            elif is_dataclass(update):
                state = update
            if current in self.graph._conditional:
                router, mapping = self.graph._conditional[current]
                current = mapping[router(state)]
            else:
                current = self.graph._edges.get(current, END)
        return state


def run_parallel(jobs: dict[str, Callable[[], Any]], *, max_workers: int = 2) -> dict[str, Any]:
    if not jobs:
        return {}
    if len(jobs) == 1:
        key, fn = next(iter(jobs.items()))
        return {key: fn()}
    results: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=min(max_workers, len(jobs))) as pool:
        futures = {pool.submit(fn): key for key, fn in jobs.items()}
        for future in as_completed(futures):
            results[futures[future]] = future.result()
    return results
