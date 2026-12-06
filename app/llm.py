
import logging
import os
from typing import Any

from langchain_openai import ChatOpenAI

logger = logging.getLogger(__name__)


def _extractive_fallback(docs: list[dict[str, Any]]) -> str:
    """Return authorized source sections without generating new facts."""

    if not docs:
        return "I don't know."

    sections = []

    for doc in docs[:3]:
        sections.append(
            f"**{doc.get('title', 'Unknown document')} "
            f"- {doc.get('section', 'Unknown section')}**\n\n"
            f"{doc.get('content', '')}"
        )

    return "\n\n---\n\n".join(sections)


def _invoke_openai(messages: list) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError("OpenAI key not configured")

    model = ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        api_key=api_key,
        temperature=0,
        timeout=15,
        max_retries=0,
    )

    response = model.invoke(messages)
    return response.content


def _invoke_lm_studio(messages: list) -> str:
    base_url = os.getenv(
        "LM_STUDIO_BASE_URL",
        "http://localhost:1234/v1",
    ).strip()

    model_name = os.getenv(
        "LM_STUDIO_MODEL",
        "local-model",
    ).strip()

    model = ChatOpenAI(
        model=model_name,
        base_url=base_url,
        api_key=os.getenv("LM_STUDIO_API_KEY", "lm-studio"),
        temperature=0,
        timeout=15,
        max_retries=0,
    )

    response = model.invoke(messages)
    return response.content


def generate_answer(
    messages: list,
    docs: list[dict[str, Any]],
) -> tuple[str, str]:
    """
    Provider priority:
        1. OpenAI
        2. LM Studio
        3. Extractive fallback

    Returns:
        (answer, provider_name)
    """

    if os.getenv("OPENAI_API_KEY", "").strip():
        try:
            answer = _invoke_openai(messages)

            if answer and answer.strip():
                logger.info("Answer generated using OpenAI")
                return answer, "openai"

        except Exception as exc:
            logger.warning(
                "OpenAI unavailable; falling back to LM Studio. "
                "Error type: %s",
                type(exc).__name__,
            )

    try:
        answer = _invoke_lm_studio(messages)

        if answer and answer.strip():
            logger.info("Answer generated using LM Studio")
            return answer, "lm_studio"

    except Exception as exc:
        logger.warning(
            "LM Studio unavailable; using extractive fallback. "
            "Error type: %s",
            type(exc).__name__,
        )

    logger.info("Using extractive answer generation")

    return _extractive_fallback(docs), "extractive"
