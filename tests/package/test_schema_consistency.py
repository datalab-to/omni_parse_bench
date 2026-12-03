"""Consistency checks for the test schema and vocabulary."""

from omni_parse_bench import vocab
from omni_parse_bench.scorers.unit_tests import runners, schema, tests


def test_schema_rows_have_unique_names_and_valid_contracts():
    assert len(schema.SCHEMA) == len(schema.ROWS)
    assert all(r.quantifier in schema.QUANTIFIERS and r.gate in schema.GATES for r in schema.ROWS)


def test_all_types_agree_on_roles_and_readings():
    assert set(tests.ARG_ROLES) == set(tests.REQUIRED) == set(runners.TYPES) == set(vocab.READS)
    assert set(vocab.READS) == set(vocab.FAMILIES)
    assert all(vocab.READS[r.type] == r.reads and vocab.FAMILIES[r.type] == r.family for r in schema.ROWS)


def test_tag_definitions_and_answers_cover_vocabulary():
    assert set(vocab.TAG_DEFINITIONS) == {*vocab.ROLES, *vocab.YES_NO, *vocab.COMPUTED}
    assert set(vocab.ANSWERS) == set(vocab.YES_NO)
