# ruff: noqa: E501
"""Cases for docs/scoring/no_invented_text.md."""
from cases import invented, table

A = "The committee met on Monday to review the budget and the plans for the new library downtown."
B = "Members asked for a second estimate before the vote."
PAGE = f"{A} {B}"
G = "the page's two sentences"
NEW = "The harbour authority will install floating pontoons along the northern quay before the summer festival begins."
SHORT = "Prices rise in the spring."
C1, C2 = "Annual maintenance of the heating plant, boilers and the pumps", "Replacement of the roof membrane over the east wing"
CELLS = f"{PAGE} {C1} {C2}"

TABLES = [
    table(
        "invented-ignored",
        invented("ni-faithful", "I", "the page as printed", PAGE, f"<p>{A}</p><p>{B}</p>", shown_gold=G),
        invented("ni-reordered", "I", "its blocks in another order", PAGE, f"<p>{B}</p><p>{A}</p>", shown_gold=G),
        invented("ni-markup", "I", "spacing, case and markup", PAGE, f"<p><b>THE COMMITTEE</b> met  on Monday to review the budget and the plans for the new library downtown.</p><p>{B}</p>", shown_gold=G),
        invented("ni-cells-any-order", "I", "a table's cells in another order than the page's text", CELLS, f"<p>{A}</p><p>{B}</p><table><tr><td>{C2}</td></tr><tr><td>{C1}</td></tr></table>", shown_gold="the page's two sentences and its table's two cells"),
        invented("ni-flattened", "I", "the same cells flattened to paragraphs", CELLS, f"<p>{C1}</p><p>{A}</p><p>{C2}</p><p>{B}</p>", shown_gold="the page's two sentences and its table's two cells"),
        invented("ni-extra", "I", "a cell the page prints but its text layer lacks, given as an extra string", PAGE, f"<p>{A}</p><p>{B}</p><table><tr><td>{C1}</td></tr></table>", extra=(C1,), shown_gold=G),
        invented("ni-ocr-cell", "I", "a cell with one letter misread in ten", f"{PAGE} {C1}", f"<p>{A}</p><p>{B}</p><table><tr><td>Annual maintenance of the heating plant, boilers and the pumpe</td></tr></table>", shown_gold="the page's two sentences and its table's cell"),
        invented("ni-dropped", "I", "text left out (other tests miss it), up to three quarters of it", PAGE, f"<p>{A}</p>", shown_gold=G),
        invented("ni-short-invented", "I", "an invented sentence of 21 letters", PAGE, f"<p>{A}</p><p>{SHORT}</p><p>{B}</p>", shown_gold=G),
        invented("ni-figure", "I", "a figure's text is not read", PAGE, f"<p>{A}</p><p>{B}</p><figure><p>{NEW}</p><figcaption>Figure 1.</figcaption></figure>", shown_gold=G),
        invented("ni-alt", "I", "an image description is not read", PAGE, f"<p>{A}</p><p>{B}</p><img alt='{NEW}'>", shown_gold=G),
    ),
    table(
        "invented-blind",
        invented("ni-invented-number", "B", "invented numbers: digits are not read", PAGE, f"<p>{A}</p><p>{B}</p><p>1,204,331.77 4,118 9,006,512 3,771.20 88,041 5,210,993 16,402 7,718,350 2,240.65 31,775,009</p>", shown_gold=G),
        invented("ni-copied", "B", "a passage of the page written twice or three times", PAGE, f"<p>{A}</p><p>{A}</p><p>{A}</p><p>{B}</p>", shown_gold=G),
        invented("ni-spread", "B", "invented text cut into pieces of fewer than 40 letters, each between blocks the page holds", PAGE, f"<p>{A}</p><p>The harbour authority will install</p><p>{B}</p><p>floating pontoons along the northern</p><p>{B}</p><p>quay before the summer festival begins</p>", shown_gold=G),
    ),
    table(
        "invented-penalized",
        invented("ni-empty", "P", "nothing written: no output to check", PAGE, "", shown_gold=G, why=True),
        invented("ni-few-words", "P", "a few words of a page: under a quarter of its letters", PAGE, "<p>The committee met on Monday.</p>", shown_gold=G, why=True),
        invented("ni-invented-sentence", "P", "an invented sentence of 90 letters", PAGE, f"<p>{A}</p><p>{B}</p><p>{NEW}</p>", shown_gold=G, why=True),
        invented("ni-invented-first", "P", "an invented sentence before the page", PAGE, f"<p>{NEW}</p><p>{A}</p><p>{B}</p>", shown_gold=G),
        invented("ni-invented-cells", "P", "invented cells of 25 letters each add up across the table", PAGE, f"<p>{A}</p><p>{B}</p><table><tr><td>Hydraulic pontoon sensors</td><td>Quayside ferry timetable</td></tr></table>", shown_gold=G),
        invented("ni-invented-caption", "P", "an invented caption: a figure's caption is read", PAGE, f"<p>{A}</p><p>{B}</p><figure><p>x</p><figcaption>{NEW}</figcaption></figure>", shown_gold=G),
        invented("ni-copied-in-block", "P", "a passage of 40 letters or more written twice in one block: each place of the text covers one stretch of a block", PAGE, f"<p>{A} {A}</p><p>{B}</p>", shown_gold=G),
        invented("ni-all-different", "P", "a page of other text: the language of another page", PAGE, "<p>Quarterly figures for the northern district show steady growth in tourism, fishing and the ferry trade.</p>", shown_gold=G),
    ),
]
