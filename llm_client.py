"""Shared LLM client supporting Anthropic Claude and AWS Bedrock Nova Lite.

Includes detailed per-call logging: phase, tokens, time, running totals.
"""

import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env", override=True)

logger = logging.getLogger(__name__)

# --- Model constants ---

CLAUDE = "claude-sonnet-4-20250514"
NOVA_LITE = "amazon.nova-lite-v1:0"

# --- Token tracking ---

_call_log = []  # List of dicts with per-call stats
_total_input_tokens = 0
_total_output_tokens = 0
_total_calls = 0


def get_token_stats() -> dict:
    """Return current session token stats."""
    return {
        "total_calls": _total_calls,
        "total_input_tokens": _total_input_tokens,
        "total_output_tokens": _total_output_tokens,
        "total_tokens": _total_input_tokens + _total_output_tokens,
        "call_log": list(_call_log),
    }


def reset_token_stats():
    """Reset token counters (call at start of a pipeline run)."""
    global _call_log, _total_input_tokens, _total_output_tokens, _total_calls
    _call_log = []
    _total_input_tokens = 0
    _total_output_tokens = 0
    _total_calls = 0


def _log_call(phase: str, label: str, model: str, input_tokens: int, output_tokens: int, elapsed: float):
    """Record and log a single API call."""
    global _total_input_tokens, _total_output_tokens, _total_calls
    _total_input_tokens += input_tokens
    _total_output_tokens += output_tokens
    _total_calls += 1

    entry = {
        "call_num": _total_calls,
        "phase": phase,
        "label": label,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "elapsed_sec": round(elapsed, 1),
        "running_total_input": _total_input_tokens,
        "running_total_output": _total_output_tokens,
        "running_total": _total_input_tokens + _total_output_tokens,
    }
    _call_log.append(entry)

    logger.info(
        "API CALL #%d | %-12s | %-30s | model=%-35s | in=%5d out=%5d (%5d) | %.1fs | RUNNING TOTAL: %d tokens",
        _total_calls, phase, label, model,
        input_tokens, output_tokens, input_tokens + output_tokens,
        elapsed, _total_input_tokens + _total_output_tokens,
    )


# --- Lazy-init clients ---

_bedrock_client = None
_anthropic_client = None


def _get_bedrock_client():
    """Lazy-init the Bedrock Runtime client."""
    global _bedrock_client
    if _bedrock_client is None:
        import boto3
        _bedrock_client = boto3.client("bedrock-runtime")
    return _bedrock_client


def _get_anthropic_client():
    """Lazy-init the Anthropic client."""
    global _anthropic_client
    if _anthropic_client is None:
        import anthropic
        _anthropic_client = anthropic.Anthropic()
    return _anthropic_client


def _generate_bedrock(system_prompt: str, user_message: str, max_tokens: int, model_id: str) -> tuple[str, int, int]:
    """Call AWS Bedrock Converse API. Returns (text, input_tokens, output_tokens)."""
    client = _get_bedrock_client()
    response = client.converse(
        modelId=model_id,
        system=[{"text": system_prompt}],
        messages=[
            {
                "role": "user",
                "content": [{"text": user_message}],
            }
        ],
        inferenceConfig={
            "maxTokens": max_tokens,
        },
    )
    text = response["output"]["message"]["content"][0]["text"]
    usage = response.get("usage", {})
    input_tokens = usage.get("inputTokens", 0)
    output_tokens = usage.get("outputTokens", 0)
    return text, input_tokens, output_tokens


def _generate_anthropic(system_prompt: str, user_message: str, max_tokens: int, model: str) -> tuple[str, int, int]:
    """Call Anthropic Messages API. Returns (text, input_tokens, output_tokens)."""
    client = _get_anthropic_client()
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": user_message,
            }
        ],
    )
    text = response.content[0].text
    input_tokens = response.usage.input_tokens
    output_tokens = response.usage.output_tokens
    return text, input_tokens, output_tokens


def generate(
    system_prompt: str,
    user_message: str,
    max_tokens: int = 2048,
    model: str = NOVA_LITE,
    phase: str = "unknown",
    label: str = "",
) -> str:
    """Generate a response from the specified LLM.

    Args:
        system_prompt: System instructions for the LLM.
        user_message: User message / content to process.
        max_tokens: Maximum tokens in the response.
        model: Model identifier. Use CLAUDE or NOVA_LITE constants.
        phase: Pipeline phase for logging (extraction/compilation/lint/verify/query).
        label: Human-readable label for this call (e.g., "day_1.md").

    Returns:
        The generated text response.
    """
    start = time.time()

    if model.startswith("claude"):
        text, input_tokens, output_tokens = _generate_anthropic(system_prompt, user_message, max_tokens, model)
    else:
        text, input_tokens, output_tokens = _generate_bedrock(system_prompt, user_message, max_tokens, model)

    elapsed = time.time() - start
    _log_call(phase, label or "unlabeled", model, input_tokens, output_tokens, elapsed)

    return text
