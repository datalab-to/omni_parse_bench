"""The roots the tests read files under, whatever folder a test sits in."""

from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parents[1]  # tests/: data/fixtures/, data/characterisation/
ROOT = TESTS_DIR.parent  # the repository
