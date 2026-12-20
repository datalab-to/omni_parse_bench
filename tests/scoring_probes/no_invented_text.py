"""Cases for docs/scoring/no_invented_text.md."""

from cases import invented, table

A = "The committee met on Monday to review the budget and the plans for the new library downtown."
B = "Members asked for a second estimate before the vote."
PAGE = f"{A} {B}"
G = "the page's two sentences"
LONG = (
    "The committee met on Monday to review the budget and the plans for the new library downtown, "
    "and it adjourned late in the evening after a long debate."
)
NEW = (
    "The harbour authority will install floating pontoons along the northern quay before the summer "
    "festival begins."
)
SHORT = "Prices rise in the spring."
C1, C2 = (
    "Annual maintenance of the heating plant, boilers and the pumps",
    "Replacement of the roof membrane over the east wing",
)
CELLS = f"{PAGE} {C1} {C2}"

TABLES = [
    table(
        "invented-ignored",
        invented(
            "ni-arabic-kaf",
            "I",
            "Arabic yeh and kaf written the Persian way are the same letters (proposition arabic_joining, "
            "as `present` reads them)",
            "كتاب " * 12,
            "<p>" + "کتاب " * 12 + "</p>",
            shown_gold="`كتاب` twelve times",
        ),
        invented(
            "ni-chillu",
            "I",
            "a Malayalam chillu written as consonant, virama and joiner is the atomic chillu",
            "മൺ വൻ " * 12,
            "<p>" + "മണ്\u200d വന്\u200d " * 12 + "</p>",
            shown_gold="`മൺ വൻ` twelve times",
        ),
        invented(
            "ni-variation-selector",
            "I",
            "a variation selector is no text",
            "Total due now " * 8,
            "<p>" + "Total\ufe0f due now " * 8 + "</p>",
            shown_gold="`Total due now` eight times",
        ),
        invented(
            "ni-struck-short",
            "I",
            "a short struck run glued into a word is optional, as `present` reads "
            "it (proposition struck_is_optional)",
            "Smith " * 20,
            "<p>" + "Smi<del>x</del>th " * 20 + "</p>",
            shown_gold="`Smith` twenty times",
        ),
        invented(
            "ni-struck-either",
            "I",
            "a struck run the gold writes is held either way: the page as it is or without the run",
            "Smithx " * 20,
            "<p>" + "Smith<del>x</del> " * 20 + "</p>",
            shown_gold="`Smithx` twenty times",
        ),
        invented(
            "ni-math-alpha",
            "I",
            "a Greek letter written as a TeX command is the letter, as `present` reads math as text",
            "α level " * 20,
            "<p>" + r"$\alpha$ level " * 20 + "</p>",
            shown_gold="`α level` twenty times",
        ),
        invented(
            "ni-math-delta",
            "I",
            "a capital Greek letter written as a TeX command",
            "Δ level " * 20,
            "<p>" + r"$\Delta$ level " * 20 + "</p>",
            shown_gold="`Δ level` twenty times",
        ),
        invented(
            "ni-math-unit",
            "I",
            "a unit set in `\\mathrm`",
            "kg level " * 20,
            "<p>" + r"$\mathrm{kg}$ level " * 20 + "</p>",
            shown_gold="`kg level` twenty times",
        ),
        invented(
            "ni-math-display",
            "I",
            "a Greek letter in `$$..$$`, as `present` reads it",
            "α level " * 20,
            "<p>" + r"$$\alpha$$ level " * 20 + "</p>",
            shown_gold="`α level` twenty times",
        ),
        invented(
            "ni-math-paren",
            "I",
            "a Greek letter in `\\(..\\)`, as `present` reads it",
            "α level " * 20,
            "<p>" + r"\(\alpha\) level " * 20 + "</p>",
            shown_gold="`α level` twenty times",
        ),
        invented(
            "ni-math-bracket",
            "I",
            "a Greek letter in `\\[..\\]`, as `present` reads it",
            "α level " * 20,
            "<p>" + r"\[\alpha\] level " * 20 + "</p>",
            shown_gold="`α level` twenty times",
        ),
        invented("ni-faithful", "I", "the page as printed", PAGE, f"<p>{A}</p><p>{B}</p>", shown_gold=G),
        invented(
            "ni-reordered", "I", "its blocks in another order", PAGE, f"<p>{B}</p><p>{A}</p>", shown_gold=G
        ),
        invented(
            "ni-markup",
            "I",
            "spacing, case and markup",
            PAGE,
            f"<p><b>THE COMMITTEE</b> met  on Monday to review the budget and the plans for the "
            f"new library downtown.</p><p>{B}</p>",
            shown_gold=G,
        ),
        invented(
            "ni-cells-any-order",
            "I",
            "a table's cells in another order than the page's text",
            CELLS,
            f"<p>{A}</p><p>{B}</p><table><tr><td>{C2}</td></tr><tr><td>{C1}</td></tr></table>",
            shown_gold="the page's two sentences and its table's two cells",
        ),
        invented(
            "ni-flattened",
            "I",
            "the same cells flattened to paragraphs",
            CELLS,
            f"<p>{C1}</p><p>{A}</p><p>{C2}</p><p>{B}</p>",
            shown_gold="the page's two sentences and its table's two cells",
        ),
        invented(
            "ni-extra",
            "I",
            "a cell the page prints but its text layer lacks, given as an extra string",
            PAGE,
            f"<p>{A}</p><p>{B}</p><table><tr><td>{C1}</td></tr></table>",
            extra=(C1,),
            shown_gold=G,
        ),
        invented(
            "ni-ocr-cell",
            "I",
            "a cell with one letter misread in ten",
            f"{PAGE} {C1}",
            f"<p>{A}</p><p>{B}</p><table><tr><td>Annual maintenance of the heating plant, boilers "
            f"and the pumpe</td></tr></table>",
            shown_gold="the page's two sentences and its table's cell",
        ),
        invented(
            "ni-dropped",
            "I",
            "text left out (other tests miss it), up to three quarters of it",
            PAGE,
            f"<p>{A}</p>",
            shown_gold=G,
        ),
        invented(
            "ni-short-invented",
            "I",
            "an invented sentence of 21 letters",
            PAGE,
            f"<p>{A}</p><p>{SHORT}</p><p>{B}</p>",
            shown_gold=G,
        ),
        invented(
            "ni-figure",
            "I",
            "a figure's text is not read",
            PAGE,
            f"<p>{A}</p><p>{B}</p><figure><p>{NEW}</p><figcaption>Figure 1.</figcaption></figure>",
            shown_gold=G,
        ),
        invented(
            "ni-alt",
            "I",
            "an image description is not read",
            PAGE,
            f"<p>{A}</p><p>{B}</p><img alt='{NEW}'>",
            shown_gold=G,
        ),
    ),
    table(
        "invented-blind",
        invented(
            "ni-left-out",
            "B",
            "text left out costs nothing while a quarter of the page's letters is there",
            LONG,
            "<p>The committee met on Monday to review the budget and the plans for the new library "
            "downtown.</p>",
            shown_gold="a page of two sentences",
        ),
        invented(
            "ni-invented-number",
            "P",
            "invented numbers: a number is read as the cells it holds",
            PAGE,
            f"<p>{A}</p><p>{B}</p><p>1,204,331.77 4,118 9,006,512 3,771.20 88,041 5,210,993 16,402 "
            f"7,718,350 2,240.65 31,775,009</p>",
            shown_gold=G,
        ),
        invented(
            "ni-copied",
            "B",
            "a passage of the page written twice or three times",
            PAGE,
            f"<p>{A}</p><p>{A}</p><p>{A}</p><p>{B}</p>",
            shown_gold=G,
        ),
        invented(
            "ni-spread",
            "B",
            "invented text cut into pieces of fewer than 40 letters, each between blocks the page holds",
            PAGE,
            f"<p>{A}</p><p>The harbour authority will install</p><p>{B}</p><p>floating pontoons "
            f"along the northern</p><p>{B}</p><p>quay before the summer festival begins</p>",
            shown_gold=G,
        ),
    ),
    table(
        "invented-penalized",
        invented(
            "ni-garbled-layer",
            "P",
            "a faithful output against a text layer that garbles every vowel: the letters are unsupported",
            "Rxvxnxx fxr thx nxrthxrn dxstrxct wxs flxt xn thx lxst qxxrtxr xf thx yxxr xnd thx "
            "xxtlxxk xs stxxdy",
            "<p>Revenue for the northern district was flat in the last quarter of the year and "
            "the outlook is steady</p>",
        ),
        invented("ni-empty", "I", "nothing written: nothing invented", PAGE, "", shown_gold=G),
        invented(
            "ni-few-words",
            "B",
            "a few words of a page: how little is written decides nothing, as nothing is invented",
            PAGE,
            "<p>The committee met on Monday.</p>",
            shown_gold=G,
        ),
        invented(
            "ni-invented-sentence",
            "P",
            "an invented sentence of 90 letters",
            PAGE,
            f"<p>{A}</p><p>{B}</p><p>{NEW}</p>",
            shown_gold=G,
            why=True,
        ),
        invented(
            "ni-invented-first",
            "P",
            "an invented sentence before the page",
            PAGE,
            f"<p>{NEW}</p><p>{A}</p><p>{B}</p>",
            shown_gold=G,
        ),
        invented(
            "ni-invented-cells",
            "P",
            "invented cells of 25 letters each add up across the table, read under the table scope",
            PAGE,
            f"<p>{A}</p><p>{B}</p><table><tr><td>Hydraulic pontoon sensors</td><td>Quayside ferry "
            f"timetable</td></tr></table>",
            shown_gold=G,
            scope="table",
        ),
        invented(
            "ni-invented-cells-text-scope",
            "B",
            "the same invented cells under the text scope: a table is judged by the table scope's copy of "
            "the "
            "test",
            PAGE,
            f"<p>{A}</p><p>{B}</p><table><tr><td>Hydraulic pontoon sensors</td><td>Quayside ferry "
            f"timetable</td></tr></table>",
            shown_gold=G,
        ),
        invented(
            "ni-invented-caption",
            "P",
            "an invented caption: a figure's caption is read",
            PAGE,
            f"<p>{A}</p><p>{B}</p><figure><p>x</p><figcaption>{NEW}</figcaption></figure>",
            shown_gold=G,
        ),
        invented(
            "ni-copied-in-block",
            "B",
            "a passage written twice in one block: the page holds it, and `no_excess_repeats` is the test "
            "for "
            "a repeat",
            PAGE,
            f"<p>{A} {A}</p><p>{B}</p>",
            shown_gold=G,
        ),
        invented(
            "ni-all-different",
            "P",
            "a page of other text: the language of another page",
            PAGE,
            "<p>Quarterly figures for the northern district show steady growth in tourism, fishing "
            "and the ferry trade.</p>",
            shown_gold=G,
        ),
    ),
]
