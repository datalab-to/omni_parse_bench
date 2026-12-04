# Per-test equivalent characters: `args.equiv`

A gold test may declare letters its page cannot tell apart (a long s and an f, `I` and `J` in old print, `v` and `\nu`):

```json
"args": {"content": {"text": "Iune", "max_diffs": 0}, "equiv": [["I", "J"], ["v", "\\nu"]]}
```

`equiv` is a non-empty list of classes; a class is a list of at least two members. A member is one grapheme, or one KaTeX
symbol command that renders as one symbol (`\nu` is `ν`). It applies to that test only, and an omitted field is the identity.

## The law

Two atoms are equal when their class representatives are. An atom is eligible when it is an ordinary letter of a Word
token (text) or a single letter-like symbol of an equation, **after** the roles are classified and the point's own fold is
applied (Words folds case; Text and Cased read the reader's fold). Nothing else moves: a Quantity, a unit, a sign, a digit,
currency, a separator, a Mark, a script, the structure of an equation, a source offset, a token edge, a budget. `I`/`J` works as
prose, but in `5 J` the `J` is a parsed unit and `5 J` is not `5 I`; `J<sup>1</sup>` is the unit with its exponent.
A mapped letter compared with a cell of another role (a unit's letter, a glued digit) is compared as it was spelled.

A class member is also matched **inside a grapheme cluster**. Khmer `ឡ` (U+17A1) and `ទ្ប` (U+1791 U+17D2 U+1794) render alike, and in a word a following vowel sign joins the cluster (`ឡាន` is the clusters `ឡា` and `ន`; `ទ្បាន` is `ទ្បា` and `ន`). Before two atoms are compared, each atom's string has every class member that occurs in it replaced by its class representative, longest members first, in one pass. With `"equiv": [["ឡ", "ទ្ប"]]` the gold `ឡាន` matches the page `ទ្បាន` at budget 0, and the reverse; `ទាន` does not match `ឡាន` at budget 0. A member is one grapheme cluster made of letters and combining marks, so a conjunct (a consonant, a coeng sign and a consonant) is a member. A class member that sits in a letter with a mark (`I` in `Í`) also maps there; the mark is kept.

## Where it applies

`present` (text, `absent`, `latex`), `order`, `repeat` (text) and `table_cell`. Every other type refuses it at load (`format`,
`verbatim`, `layout_kind`, `layout_absent`, `page_near_empty`, `no_excess_repeats`, a `blank_after` or number `present`).
It is read on the chain, in the cells of the gold and of the output, in the Mark law and in the equation matcher; a declaration is never derived from an output.
`absent` and `present` use the same witnesses with opposite quantifiers; `repeat` counts distinct source spans, never spellings.
Verdicts of counts and `absent` have no direction, as without the field.

## Load errors (test id and class named)

singleton, empty or duplicate class; two spellings of one symbol (`\nu` and `ν`); overlap; two classes that meet
after the Words case fold; a class the built-in fold already makes one symbol (`ſ`/`s`: NFKC; `ſ`/`f` is valid); digits, signs,
dashes, currency, separators, whitespace, format characters, brackets and script markers; more than one grapheme; an unknown or
structural command (`\frac`, `\mathfrak{J}`); a class none of whose members occurs in an eligible text or equation of the test.

Math keeps the font: `\mathfrak{I}` and `\mathfrak{J}` are equal under `[["I","J"]]`; a styled letter against an unstyled one follows the existing
math policy, which `equiv` does not change.
