"""Helpers for returning database results safely from agent tools."""
import json


def as_json(value):
    """Serialize query results into a non-empty tool response."""
    if value is None or value == [] or value == {} or value == "":
        return "No results found."
    return json.dumps(value, default=str)
