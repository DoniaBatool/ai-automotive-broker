from app.schemas.dealer_quote import DealerQuote
from app.services.openai_service import _strict_json_schema


def test_strict_schema_lists_every_property_as_required():
    """OpenAI's strict Structured Outputs mode rejects a schema unless
    every property is in "required" (optional fields are represented as
    a null-type union instead, but the key itself stays mandatory)."""
    schema = _strict_json_schema(DealerQuote)
    assert set(schema["required"]) == set(schema["properties"].keys())


def test_strict_schema_disallows_additional_properties():
    schema = _strict_json_schema(DealerQuote)
    assert schema["additionalProperties"] is False
