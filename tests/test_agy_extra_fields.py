"""12-19: a stray key the schema forbids is dropped and recorded; nothing else changes."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from agy_backend import drop_extra_fields

SCHEMA = {'type': 'object', 'additionalProperties': False, 'properties': {
    'solutions': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'properties': {'title': {'type': 'string'}}}},
    'free': {'type': 'object', 'properties': {}}}}


def test_drops_only_forbidden_keys():
    v = {'solutions': [{'title': 'a', 'sections_unused_placeholder': []}, {'title': 'b'}], 'free': {'x': 1}, 'junk': 2}
    assert drop_extra_fields(v, SCHEMA) == ['$.junk', '$.solutions[0].sections_unused_placeholder']
    assert v == {'solutions': [{'title': 'a'}, {'title': 'b'}], 'free': {'x': 1}}


def test_clean_output_untouched():
    v = {'solutions': [{'title': 'a'}]}
    assert drop_extra_fields(v, SCHEMA) == [] and v == {'solutions': [{'title': 'a'}]}
