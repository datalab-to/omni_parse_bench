"""Relations of per-character format marks on reader tokens (M940-M942; Wave 1 Step 7a) and the
one-reader format scorer (M943-M944; Wave 1 Step 7b): every token produced by `reader.read` and
`reader.tokenize` carries per-character format marks from the one WHATWG parse, identically for
page and gold (P4), without changing the token stream, and `layout_format.format_mark` reads them
directly with no second HTML parser, no second fold, and no letter aligner.
"""

import dataclasses
import string

import html5lib
from hypothesis import given
from hypothesis import strategies as st
from support.answers import TESTS, answer

from metamorphic import test_marks, test_marks_one_parser
from metamorphic.common import HOLDS, escaped, passes, pool_shard, relation
from omni_parse_bench.reading import reader, views
from omni_parse_bench.reading.reader import htmltree, markmap, records
from omni_parse_bench.scorers.unit_tests import layout_format

LETTERS = st.text(string.ascii_lowercase, min_size=3, max_size=7)
TRIPLE = st.lists(LETTERS, min_size=3, max_size=3, unique=True).map(
    lambda ws: (ws[0] + " ", ws[1], " " + ws[2])
)


def _token_flat(doc: records.Document) -> tuple[str, tuple[frozenset[str], ...]]:
    """Flatten `doc.tokens` via `markmap.tokens_to_marked` and verify `len(t.marks)` on every token."""
    for t in doc.tokens:
        s = t.canon if t.cls == reader.MATH else t.text
        assert len(t.marks) == len(s), f"len(marks)={len(t.marks)} != len({s!r})={len(s)} on {t!r}"
    m = markmap.tokens_to_marked(doc.tokens)
    return m.text, m.marks


def _non_mark_fields(t: reader.Token) -> tuple:
    return tuple(getattr(t, f.name) for f in dataclasses.fields(reader.Token) if f.name != "_marks")


@relation(
    HOLDS,
    domain="pages of up to 6 pieces from test_marks.PIECES, all 28 WHATWG-equivalent pairs "
    "of test_marks_one_parser._cases, "
    "and M65 trees (up to 4 trees of depth 3 of nested mark elements, plain spans and canceling "
    "styles), for both output=True (page) and output=False (gold)",
    pool=None,
)
@given(
    st.lists(st.tuples(st.sampled_from(test_marks.PIECES), LETTERS), min_size=1, max_size=6),
    st.lists(test_marks._tree(3), min_size=1, max_size=4),
    TRIPLE,
    st.integers(0, 27),
)
def test_token_marks_match_marks_read_on_whatwg_pieces_and_tree_domains(pieces, trees, triple, case_idx):
    """On every page in `test_marks.PIECES`, every WHATWG-equivalent pair in `test_marks_one_parser._cases`,
    and every tree in the M65 tree domain, each token character's `Token.marks` matches the WHATWG tree's
    marks identically for page (`output=True`) and gold (`output=False`, P4). [M940]
    Why it matters for a score: carrying format marks directly on reader tokens guarantees that `format` and
    every chain test read the exact same WHATWG parse and character-level marks with no second reader."""
    # 1. PIECES domain: page and gold agree, and token text matches the folded reader text
    pieces_html = "".join(piece.format(w=w) for piece, w in pieces)
    got_out = _token_flat(reader.read(pieces_html, output=True))
    got_gold = _token_flat(reader.read(pieces_html, output=False))
    assert got_out == got_gold, (pieces_html, got_out, got_gold)
    assert got_out[0] == markmap.fold_chars(reader.read(pieces_html).text)

    # 2. M65 tree domain: checked directly against the independent WHATWG html5lib tree model
    tree_html = "<p>" + "".join(test_marks._html(t) for t in trees) + "</p>"
    body = html5lib.parse(tree_html, treebuilder="etree", namespaceHTMLElements=False, scripting=True).find(
        "body"
    )
    expected_words = test_marks._expected_et(body)
    expected_text = "".join(w for w, _ in expected_words)
    expected_marks = tuple(mk for w, mk in expected_words for _ in w)
    for out in (True, False):
        got = _token_flat(reader.read(tree_html, output=out))
        assert got == (expected_text, expected_marks), (out, tree_html, got, expected_words)

    # 3. WHATWG-equivalent pairs from test_marks_one_parser: raw and canonical produce identical Token.marks
    before, span, after = triple
    label, raw_html, canon_html, _, _ = test_marks_one_parser._cases(before, span, after)[case_idx]
    for out in (True, False):
        got_raw = _token_flat(reader.read(raw_html, output=out))
        got_canon = _token_flat(reader.read(canon_html, output=out))
        assert got_raw == got_canon, (label, out, raw_html, canon_html, got_raw, got_canon)


@relation(
    HOLDS,
    domain="all 17 styled forms (math alphanumeric letters, combining overlays U+0332/U+0335/U+0336, "
    "LaTeX style commands), all 14 script written forms (element, glyph, glyph+element, $, \\(, "
    "<math>, standalone script with FROM_MATHS), inert <math> MathML, caret exponents, style cancellations, "
    "and coalesced `$` segments, both marked and plain directions, page and gold",
    pool=None,
)
@given(
    TRIPLE,
    st.sampled_from([(k, i) for k, v in test_marks.STYLED_FORMS.items() for i in range(len(v))]),
    st.sampled_from(["sup", "sub"]),
    st.integers(0, 6),
    st.text("0123456789", min_size=1, max_size=3),
)
def test_token_marks_match_marks_read_across_styles_overlays_glyphs_math_and_inert(
    triple, styled_pick, script_kind, script_form, digits
):
    """Token per-character marks carry the exact format marks across styled letters, combining overlays,
    LaTeX math scripts and style commands (including `FROM_MATHS`), Unicode script glyphs, inert `<math>`
    subtrees, caret exponents, style cancellations, and coalesced `$` segments, in both marked and plain
    directions for page and gold. [M941]
    Why it matters for a score: every equivalent spelling of a format mark carries the exact same
    per-character
    mark set on the reader's tokens."""
    before, span, after = triple
    kind, form_idx = styled_pick
    styled_html = f"<p>{before}{test_marks.STYLED_FORMS[kind][form_idx](span)}{after}</p>"
    plain_html = f"<p>{before}{span}{after}</p>"

    # Positive direction: styled form carries `kind` on `span` and agrees across output=True and output=False
    got_s_out = _token_flat(reader.read(styled_html, output=True))
    got_s_gold = _token_flat(reader.read(styled_html, output=False))
    assert got_s_out == got_s_gold, (kind, form_idx, styled_html)
    assert any(kind in mk for mk in got_s_out[1]), (kind, styled_html, got_s_out)

    # Negative direction: plain form carries no marks
    for out in (True, False):
        got_p = _token_flat(reader.read(plain_html, output=out))
        assert all(not mk for mk in got_p[1])

    # Script written forms (element, glyph, math $, \(, <math>, FROM_MATHS)
    script_html = f"<p>{before}w{test_marks.written_forms(script_kind)[script_form]('d', digits)}{after}</p>"
    got_sc_out = _token_flat(reader.read(script_html, output=True))
    got_sc_gold = _token_flat(reader.read(script_html, output=False))
    assert got_sc_out == got_sc_gold, (script_kind, script_form, script_html)
    assert any(script_kind in mk for mk in got_sc_out[1])

    # Inert <math> with MathML children carries no mark even inside <b>, while bare <math>x^d</math>
    # carries sup + FROM_MATHS
    inert_html = f"<p><b><math><msup><mi>x</mi><mn>{digits}</mn></msup></math></b></p>"
    bare_math_html = f"<p><b><math>x^{{{digits}}}</math></b></p>"
    for out in (True, False):
        assert all(not mk for mk in _token_flat(reader.read(inert_html, output=out))[1])
        bm_t, bm_m = _token_flat(reader.read(bare_math_html, output=out))
        assert bm_t == f"x{digits}"
        assert bm_m[0] == frozenset({"bold"})
        assert all(mk == frozenset({"bold", "sup", markmap.FROM_MATHS}) for mk in bm_m[1:])

    # Style cancellations (`text-decoration:none` drops underline on <u>/<ins> but keeps inserted on <ins>)
    cancel_html = (
        f'<p><u style="text-decoration:none">{span}</u> <ins style="text-decoration:none">{span}</ins></p>'
    )
    for out in (True, False):
        ct, cm = _token_flat(reader.read(cancel_html, output=out))
        assert ct == span + span
        assert all(mk == frozenset() for mk in cm[: len(span)])
        assert all(mk == frozenset({"inserted"}) for mk in cm[len(span) :])

    # Inside <code>, caret exponents never acquire `sup` or `FROM_MATHS`
    code_html = f"<p><code>x^{digits}</code></p>"
    for out in (True, False):
        got_t, got_m = _token_flat(reader.read(code_html, output=out))
        assert got_t == f"x{digits}"
        assert got_m == (frozenset({"code"}),) * len(got_t)

    # `$(a) + (b)$ + c` (operator inside math repeated after it): marks agree across output=True and
    # output=False
    for h_mid in (
        "<p>$(a) + (b)$ + c</p>",
        f"<p><b>$(a) + (b)$</b> + <i>{span}</i></p>",
        f"<p><b>$(a^{{{digits}}}) + (b)$</b> + <i>{span}</i></p>",
    ):
        assert _token_flat(reader.read(h_mid, output=True)) == _token_flat(
            reader.read(h_mid, output=False)
        ), h_mid

    # Coalesced equal-markup segments containing `$` with no math span (`align_project_math`
    # early-return guard)
    for h_coal in (
        "<p>¨ $</p>",
        "<p><b>¨ $</b></p>",
        "<p>US$1½€ \\$12.5 mM</p>",
        "<p><b>US$1½€ \\$12.5 mM</b></p>",
    ):
        got_out = _token_flat(reader.read(h_coal, output=True))
        got_gold = _token_flat(reader.read(h_coal, output=False))
        assert got_out == got_gold, (h_coal, got_out, got_gold)

    # P4 gold tokenize symmetry on plain text with glyphs / styled letters / carets
    gold_str = f"x² 𝐭 y^{digits}"
    tok_gold = reader.tokenize(gold_str)
    doc_gold = reader.read(f"<p>{gold_str}</p>", output=False)
    assert [t.marks for t in tok_gold] == [t.marks for t in doc_gold.tokens]


_STYLE_SPECS = [
    ("bold", '<span style="font-weight:bold">{}</span>', '<span style="font-weight:normal">{}</span>'),
    ("italic", '<span style="font-style:italic">{}</span>', '<span style="font-style:normal">{}</span>'),
    (
        "underline",
        '<span style="text-decoration:underline">{}</span>',
        '<span style="text-decoration:none">{}</span>',
    ),
    (
        "sup",
        '<span style="vertical-align:super">{}</span>',
        '<span style="vertical-align:baseline">{}</span>',
    ),
    ("sub", '<span style="vertical-align:sub">{}</span>', '<span style="vertical-align:baseline">{}</span>'),
]


@relation(
    HOLDS,
    domain="3-word phrases x 5 inline CSS mark/cancel pairs (bold, italic, underline, sup, sub) + subword "
    "splits with <b>/<i>/<u>/<ins>, both output=True and output=False",
    pool=None,
)
@given(
    TRIPLE,
    st.sampled_from(_STYLE_SPECS),
    st.sampled_from([("b", "bold"), ("i", "italic"), ("u", "underline"), ("ins", "inserted")]),
)
def test_format_marks_never_change_the_token_stream(triple, style_spec, tag_spec):
    """Adding, canceling, or splitting format marks never changes the token stream (`reader.md` "Tokens are
    fixed"): style-only marks keep every existing `Token` field identical to the plain page while updating
    only `Token.marks`, and splitting a word across inline formatting elements keeps one `Word` token with
    per-character `Token.marks`. [M942]
    Why it matters for a score: tokens are fixed per output, so adding per-character format marks cannot alter
    any existing text, number, order, repeat, table_cell or verbatim verdict."""
    before, span, after = triple
    kind, marked_tmpl, plain_tmpl = style_spec
    plain_html = f"<p>{before}{span}{after}</p>"
    marked_html = f"<p>{before}{marked_tmpl.format(span)}{after}</p>"
    canceled_html = f"<p>{before}{plain_tmpl.format(span)}{after}</p>"

    for out in (True, False):
        d_plain = reader.read(plain_html, output=out)
        d_marked = reader.read(marked_html, output=out)
        d_canceled = reader.read(canceled_html, output=out)

        assert [_non_mark_fields(t) for t in d_marked.tokens] == [_non_mark_fields(t) for t in d_plain.tokens]
        assert [_non_mark_fields(t) for t in d_canceled.tokens] == [
            _non_mark_fields(t) for t in d_plain.tokens
        ]

        span_tok_marked = [t for t in d_marked.tokens if t.text == span][0]
        span_tok_plain = [t for t in d_plain.tokens if t.text == span][0]
        span_tok_canceled = [t for t in d_canceled.tokens if t.text == span][0]
        assert all(kind in mk for mk in span_tok_marked.marks)
        assert all(kind not in mk for mk in span_tok_plain.marks)
        assert all(kind not in mk for mk in span_tok_canceled.marks)

    tag, tag_kind = tag_spec
    mid = len(span) // 2
    split_html = f"<p>{span[:mid]}<{tag}>{span[mid]}</{tag}>{span[mid + 1 :]}</p>"
    whole_html = f"<p>{span}</p>"
    for out in (True, False):
        d_split = reader.read(split_html, output=out)
        d_whole = reader.read(whole_html, output=out)
        assert len(d_split.tokens) == 1 and d_split.tokens[0].cls == reader.WORD
        assert [_non_mark_fields(t) for t in d_split.tokens] == [_non_mark_fields(t) for t in d_whole.tokens]
        tok = d_split.tokens[0]
        assert all(tag_kind not in tok.marks[i] for i in range(mid))
        assert tag_kind in tok.marks[mid]
        assert all(tag_kind not in tok.marks[i] for i in range(mid + 1, len(span)))


# -------------------------------------------------------------------------------------- Step 7b: M943-M944
@relation(
    HOLDS,
    domain="3-word phrases x all 8 mark kinds + Turkish dotless-i (ISTANBUL vs ıstanbul, İSTANBUL vs "
    "i̇stanbul, İSTANBUL vs ISTANBUL) + subword splits, positive and negative directions, checking "
    "zero reparses",
    pool=None,
)
@given(TRIPLE, st.sampled_from(markmap.KINDS))
def test_format_scorer_reads_token_marks_from_the_one_parse_without_reparsing(triple, kind):
    """`layout_format.format_mark` scores both positive and negative format tests directly from `Token.marks`
    on the reader's cached WHATWG parse with zero reparses, and handles chain casing equivalences (such as
    Turkish `I`/`ı`) through `chain.cost._sub` in both directions. [M943]
    Why it matters for a score: eliminating the second HTML reader and letter aligner guarantees `format`
    and `present` see the exact same tokens and casing rules."""
    before, span, after = triple
    wrap = test_marks.SPELLINGS[kind][0]
    marked_html = f"<p>{escaped(before)}{wrap.format(escaped(span))}{escaped(after)}</p>"
    plain_html = f"<p>{escaped(before)}{escaped(span)}{escaped(after)}</p>{test_marks.elsewhere(kind)}"
    pos_test = layout_format.Format(before, span, after, 0, (kind,), ())
    neg_test = layout_format.Format(before, span, after, 0, (), (kind,))

    # Warm the reader's cached parse, then confirm format_mark incurs 0 additional parses
    htmltree.parse_readonly.cache_clear()
    reader.read(marked_html)
    before_info = htmltree.parse_readonly.cache_info()
    ok_pos_marked, _ = layout_format.format_mark(pos_test, views.html(marked_html))
    ok_neg_marked, _ = layout_format.format_mark(neg_test, views.html(marked_html))
    after_info = htmltree.parse_readonly.cache_info()
    assert after_info.misses == before_info.misses, (before_info, after_info)

    # Both directions: marked vs plain, plus spill onto neighbours fails positive test
    assert ok_pos_marked is True and ok_neg_marked is False
    assert layout_format.format_mark(pos_test, views.html(plain_html))[0] is False
    assert layout_format.format_mark(neg_test, views.html(plain_html))[0] is True
    spill_html = f"<p>{wrap.format(escaped(before + span + after))}</p>"
    assert layout_format.format_mark(pos_test, views.html(spill_html))[0] is False

    # Chain casing equivalence (Turkish dotless-i) in both directions without a Turkish special case
    tr_pos = layout_format.Format(before, "ISTANBUL", after, 0, (kind,), ())
    tr_neg = layout_format.Format(before, "ISTANBUL", after, 0, (), (kind,))
    tr_marked = f"<p>{escaped(before)}{wrap.format('ıstanbul')}{escaped(after)}</p>"
    tr_plain = f"<p>{escaped(before)}ıstanbul{escaped(after)}</p>{test_marks.elsewhere(kind)}"
    assert layout_format.format_mark(tr_pos, views.html(tr_marked))[0] is True
    assert layout_format.format_mark(tr_neg, views.html(tr_marked))[0] is False
    assert layout_format.format_mark(tr_pos, views.html(tr_plain))[0] is False
    assert layout_format.format_mark(tr_neg, views.html(tr_plain))[0] is True
    # Dotted capital İ still never matches plain I
    tr_mismatch = layout_format.Format(before, "İSTANBUL", after, 0, (kind,), ())
    assert (
        layout_format.format_mark(
            tr_mismatch, views.html(f"<p>{escaped(before)}{wrap.format('ISTANBUL')}{escaped(after)}</p>")
        )[0]
        is False
    )

    # Folded multi-char sequence (a0 < b0 in foldmap): composed char carries the intersection of its
    # raw chars' marks
    accent_pos = layout_format.Format(before, "café", after, 0, ("bold",), ())
    accent_whole = f"<p>{escaped(before)}<b>cafe\u0301</b>{escaped(after)}</p>"
    accent_split = f"<p>{escaped(before)}<b>cafe</b>\u0301{escaped(after)}</p>"
    assert layout_format.format_mark(accent_pos, views.html(accent_whole))[0] is True
    assert layout_format.format_mark(accent_pos, views.html(accent_split))[0] is False
    # Partly marked folded quotes (`<b>'</b>'` -> `"` carries intersection `frozenset()`;
    # `<b>''</b>` carries `bold`)
    q_whole = _token_flat(reader.read("<p><b>''</b></p>"))
    q_split = _token_flat(reader.read("<p><b>'</b>'</p>"))
    assert q_whole == ('"', (frozenset({"bold"}),))
    assert q_split == ('"', (frozenset(),))


@relation(
    HOLDS,
    domain="all fixture format tests in tests/fixtures (positive and negative, own answer vs plain page)",
    pool=None,
)
def test_format_scorer_agrees_with_token_marks_across_real_fixture_format_tests():
    """Every fixture `format` test passes on its own answer via `layout_format.format_mark` (reading
    `Token.marks` directly) and gets the opposite verdict on the unmarked plain page (with a mark elsewhere
    for negative tests). [M944]
    Why it matters for a score: moving `format` onto `Token.marks` and deleting `math/marks.py` and the
    letter aligner preserves every real fixture verdict in both directions."""
    fmt_tests = [t for t in pool_shard(TESTS) if t.test_type == "format"]
    for t in fmt_tests:
        ans = answer(t)["html"]
        assert passes(t.params, ans), (t.id, t.params, ans)
        plain = (
            f"<p>{escaped(t.params.before or '')}{escaped(t.params.span)}{escaped(t.params.after or '')}</p>"
        )
        if t.params.marks:
            assert not passes(t.params, plain), (t.id, plain)
        else:
            ev = test_marks.elsewhere(t.params.absent[0])
            assert passes(t.params, plain + ev), (t.id, plain + ev)
            assert not passes(t.params, plain), (t.id, plain)
