"""Shared LLM client using AWS Bedrock with Amazon Nova Lite."""

import boto3

MODEL_ID = "amazon.nova-lite-v1:0"

_bedrock_client = None


def _get_client():
    """Lazy-init the Bedrock Runtime client."""
    global _bedrock_client
    if _bedrock_client is None:
        _bedrock_client = boto3.client("bedrock-runtime")
    return _bedrock_client


def generate(system_prompt: str, user_message: str, max_tokens: int = 2048) -> str:
    """Call Bedrock Converse API and return the text response."""
    client = _get_client()
    response = client.converse(
        modelId=MODEL_ID,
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
    return response["output"]["message"]["content"][0]["text"]
