"""Building the chat model, and structured output that gets a second chance."""

import logging
from typing import TypeVar

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import BaseModel

from talent_scout.config import Settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

CORRECTION = (
    "Your last answer did not fit the required format: {problem}\n"
    "Answer again and follow the format exactly."
)


class StructuredOutputError(RuntimeError):
    """No valid answer from the model after every attempt."""


def build_chat_model(model_id: str, settings: Settings) -> BaseChatModel:
    options = {}
    if model_id.startswith("anthropic:") and settings.llm_effort:
        options["reasoning_effort"] = settings.llm_effort
    return init_chat_model(model_id, timeout=120, max_retries=2, **options)


def structured_call(
    model: BaseChatModel,
    schema: type[T],
    messages: list[BaseMessage],
    *,
    fallback: BaseChatModel | None = None,
) -> T:
    """Ask for a `schema` object. Malformed output is sent back once with the error.

    A fallback model, if there is one, gets the last attempt.
    """
    prompt, problem, unreachable = messages, "", None
    for current in [model, model] + ([fallback] if fallback else []):
        if current is unreachable:
            continue
        try:
            answer = current.with_structured_output(schema, method="json_schema").invoke(prompt)
            return schema.model_validate(answer)
        except ValueError as exc:  # covers Pydantic's and LangChain's parsing errors
            problem = str(exc)[:500]
            prompt = [*messages, HumanMessage(CORRECTION.format(problem=problem))]
        except Exception as exc:  # network, login and overload errors differ per provider
            # The provider's SDK has retried already, so asking again would only add a wait.
            problem, unreachable = f"{type(exc).__name__}: {str(exc)[:200]}", current
        log.warning("%s: no usable answer from the model: %s", schema.__name__, problem)
    raise StructuredOutputError(f"{schema.__name__}: {problem}")
