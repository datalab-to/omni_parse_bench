"""A page nested past Python's recursion limit is read like any other (tables._soup_of builds its tree
iteratively), so its tests are scored, not failed by a scorer error."""


from hypothesis import strategies as st


MIN_DEEP_NESTING = 1_500
MAX_DEEP_NESTING = 5_000
DEEP_NESTING_EXAMPLES = 5
MIN_CELL_LEN = 1
MAX_CELL_LEN = 8
HEADING_LEVELS = (0, 1)

UNICODE_CELL_TEXT = st.text(
    alphabet=st.characters(categories=("L", "Nd")),
    min_size=MIN_CELL_LEN,
    max_size=MAX_CELL_LEN,
)
