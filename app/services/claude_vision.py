import base64

from flask import current_app

RECEIPT_TOOL = {
    "name": "record_receipt",
    "description": "Record the structured contents of a receipt image.",
    "input_schema": {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "unit_price": {"type": "number", "description": "Price per unit in the receipt's currency, decimal dollars"},
                        "quantity": {"type": "integer", "minimum": 1},
                    },
                    "required": ["name", "unit_price", "quantity"],
                },
            },
            "subtotal": {"type": "number"},
            "tax": {"type": "number"},
            "tip": {"type": "number"},
            "total": {"type": "number"},
            "currency": {"type": "string", "description": "3-letter currency code, default USD"},
        },
        "required": ["items", "subtotal", "tax", "tip", "total"],
    },
}


class ReceiptExtractionError(Exception):
    pass


def extract_receipt(image_bytes: bytes, media_type: str) -> dict:
    """Call Claude's vision API to pull structured line items off a receipt photo.

    Always returns a dict shaped like RECEIPT_TOOL's schema. Raises ReceiptExtractionError
    on API/parsing failure so callers can fall back to a blank editable form.
    """
    api_key = current_app.config["ANTHROPIC_API_KEY"]
    if not api_key:
        raise ReceiptExtractionError("ANTHROPIC_API_KEY is not configured")

    try:
        import anthropic
    except ImportError as exc:
        raise ReceiptExtractionError("anthropic package not installed") from exc

    client = anthropic.Anthropic(api_key=api_key)
    b64_image = base64.standard_b64encode(image_bytes).decode("ascii")

    try:
        response = client.messages.create(
            model=current_app.config["ANTHROPIC_MODEL"],
            max_tokens=2048,
            temperature=0,
            tools=[RECEIPT_TOOL],
            tool_choice={"type": "tool", "name": "record_receipt"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": b64_image,
                            },
                        },
                        {
                            "type": "text",
                            "text": (
                                "Extract every line item, the subtotal, tax, tip, and total "
                                "from this receipt. If tip or tax isn't present, use 0."
                            ),
                        },
                    ],
                }
            ],
        )
    except Exception as exc:  # network/auth/rate-limit errors from the SDK
        raise ReceiptExtractionError(str(exc)) from exc

    for block in response.content:
        if getattr(block, "type", None) == "tool_use" and block.name == "record_receipt":
            return block.input

    raise ReceiptExtractionError("Claude did not return a record_receipt tool call")
