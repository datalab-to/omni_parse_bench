# ruff: noqa: E501
"""Cases for docs/scoring/order.md."""
from cases import order, table

TABLES = [
    table(
        "order-rules",
        order("ord-pass", "I", "in order, in two blocks", "Alpha", "Beta", "<p>Alpha</p><p>Beta</p>"),
        order("ord-fold", "P", "case is free; a word split by a space costs an edit (law: space_charged_words)", "Alpha", "Beta", "<p>ALPHA</p><p>Be ta</p>"),
        order("ord-leaders", "I", "leaders", "Alpha", "Beta", "<p>Alpha ......</p><p>Beta</p>"),
        order("ord-line-hyphen", "I", "a word broken at a line end", "developers", "Beta", "<p>develop- ers</p><p>Beta</p>"),
        order("ord-any-pair", "B", "any pair in order decides", "Alpha", "Beta", "<p>Beta</p><p>Alpha</p><p>Beta</p>"),
        order("ord-glued", "P", "no word edge: a glued word is not cut (law: glue_edges)", "Alpha", "Beta", "AlphaBeta"),
        order("ord-overlap", "P", "the two overlap: `before` must end before `after` starts (law: order windows)", "Alpha Beta", "Beta", "Alpha Beta"),
        order("ord-alt", "P", "an image description has no place in the order: alt text is not page text (law: alt_text_out)", "Alpha", "Beta", "<img alt='Alpha'><p>Beta</p>"),
        order("ord-reversed", "P", "reversed", "Alpha", "Beta", "<p>Beta</p><p>Alpha</p>", why=True),
        order("ord-missing", "P", "one string missing", "Alpha", "Beta", "<p>Beta</p>", why=True),
        order("ord-same-start", "P", "both start at the same place", "Alpha", "Alpha Beta", "Alpha Beta"),
        order("ord-table", "P", "table cells in the other order", "Alpha", "Beta", "<table><tr><td>Beta</td><td>Alpha</td></tr></table>"),
        order("ord-transposition", "I", "two letters swapped is one edit (law: osa)", "Alpha", "Beta", "<p>Alhpa</p><p>Beta</p>", md=1),
        order("ord-transposition-2", "I", "the same with 2 edits", "Alpha", "Beta", "<p>Alhpa</p><p>Beta</p>", md=2),
        order("ord-more-edits", "P", "neither budget finds a word the page does not hold whole (law: word_edges, space_charged_words)", "aa", "a ba", "<p>b b a ab ab</p>", md=1),
        order("ord-digit-exact", "P", "with an edit to spend, a changed digit", "Total: 41", "ZZZ", "<p>Total: 40</p><p>ZZZ</p>", md=1),
        order("ord-digit-point", "P", "with an edit to spend, a decimal point inserted", "Total 12", "ZZZ", "<p>Total 1.2</p><p>ZZZ</p>", md=2),
        order("ord-sign-lost", "P", "a lost minus sign", "Net -5 total", "ZZZ", "<p>Net 5 total</p><p>ZZZ</p>", md=2),
        order("ord-sign-added", "P", "a minus sign added", "Net 5 total", "ZZZ", "<p>Net -5 total</p><p>ZZZ</p>", md=2),
        order("ord-decimal-comma", "P", "a comma for the decimal point", "Rate 1.2 per", "ZZZ", "<p>Rate 1,2 per</p><p>ZZZ</p>", md=1),
        order("ord-plus-lost", "P", "a lost plus sign", "Dose +1.55 mg", "ZZZ", "<p>Dose 1.55 mg</p><p>ZZZ</p>", md=2),
        order("ord-digit-letter", "I", "a letter edit beside a number", "Total: 41", "ZZZ", "<p>Totel: 41</p><p>ZZZ</p>", md=1),
        order("ord-digit-edge", "P", "a digit continues a number", "Total: 40", "ZZZ", "<p>Total: 400</p><p>ZZZ</p>", why=True),
        order("ord-footnote", "I", "a footnote marker inside the phrase is free (law: marks_free)", "Smith and Jones", "ZZZ", "<p>Smith[1] and Jones</p><p>ZZZ</p>"),
        order("ord-compound", "I", "hyphenated compound broken at a line end", "self-aware", "ZZZ", "<p>self- aware</p><p>ZZZ</p>"),
        order("ord-case-hyphen", "I", "a line-end hyphen in capitals reads as in lower case", "RE- M", "ZZZ", "<p>re- m</p><p>ZZZ</p>"),
    ),
]
