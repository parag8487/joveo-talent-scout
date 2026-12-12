"""A chat model that answers from a script, so graph tests need no API key."""

from collections import Counter
from collections.abc import Callable
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import PrivateAttr

Answer = Any | Callable[[list[BaseMessage]], Any]


class ScriptedModel(BaseChatModel):
    """Gives queued answers per output schema, and under "tools" for tool calls.

    An answer is a value, an exception to raise, or a function of the messages. The last
    one for a key is repeated once the queue runs out.
    """

    _script: dict[str, list[Answer]] = PrivateAttr()
    _calls: Counter = PrivateAttr(default_factory=Counter)
    _seen: list[str] = PrivateAttr(default_factory=list)

    def __init__(self, script: dict[str, list[Answer]]) -> None:
        super().__init__()
        self._script = script

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def calls(self, key: str) -> int:
        return self._calls[key]

    @property
    def last_prompt(self) -> str:
        return self._seen[-1]

    def with_structured_output(self, schema, **kwargs):  # type: ignore[override]
        return RunnableLambda(
            lambda messages: schema.model_validate(self._next(schema.__name__, messages))
        )

    def bind_tools(self, tools, **kwargs):  # type: ignore[override]
        def answer(messages: list[BaseMessage]) -> AIMessage:
            calls = self._next("tools", messages)
            return AIMessage("", tool_calls=[{**c, "id": str(i)} for i, c in enumerate(calls)])

        return RunnableLambda(answer)

    def _next(self, key: str, messages: list[BaseMessage]) -> Any:
        queue = self._script.get(key)
        if not queue:
            raise ConnectionError(f"nothing scripted for {key}")
        self._seen.append("\n".join(str(m.content) for m in messages))
        answer = queue[min(self._calls[key], len(queue) - 1)]
        self._calls[key] += 1
        if callable(answer):
            answer = answer(messages)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        raise NotImplementedError("the agent only uses structured output and tool calls")
