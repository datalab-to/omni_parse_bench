"""Cases for docs/scoring/table_cell.md. Most run on the fixtures below; `A[1,240 -> 1240]` is
fixture A with that
text replaced."""

from cases import cell, table

EMPTY, END = {"empty": True}, {"end": True}

FIXTURES = {
    "table-a": "<table><thead><tr><th>Year</th><th>Total</th></tr></thead>\n"
    "<tr><td>2024</td><td>1,240</td></tr><tr><td>2025</td><td>1,300</td></tr></table>",
    "table-b": "<table><tr><th colspan=2>Group</th></tr><tr><th>A</th><th>B</th></tr>\n"
    "<tr><td>5</td><td>6</td></tr></table>",
    "table-c": "<table><tr><th>A</th><th>B</th></tr><tr><td colspan=2>Cohort 1</td></tr>\n"
    "<tr><td rowspan=2>Male</td><td>5</td></tr><tr><td>6</td></tr></table>",
}
SPAN3 = (
    '<table><tr><th></th><th colspan="3">Analysis</th></tr><tr><th></th><th>chi2</th>'
    "<th>df</th><th>P-value</th></tr>"
    '<tr><td>Living status</td><td colspan="3">13.9<br>1<br>&lt; 0.001</td></tr></table>'
)
SPAN4 = (
    '<table><tr><th></th><th>Male</th><th colspan="3">Analysis</th></tr><tr><th></th>'
    "<th></th><th>chi2</th><th>df</th>"
    '<th>P-value</th></tr><tr><td>Living status</td><td colspan="4">13.9<br>1<br>&lt; 0.001</td></tr></table>'
)
A, B, C = (FIXTURES[k].replace("\n", "") for k in ("table-a", "table-b", "table-c"))


def a(old: str, new: str) -> str:
    return A.replace(old, new)


def show(name: str, old: str = "", new: str = "") -> str:
    return f"{name}" + (f"[`{old}` → `{new}`]" if old else "")


NESTED = (
    "<table><thead><tr><th>Income</th><th>Costs</th></tr></thead><tr><td><table><tr><td>Wages</td><td>$ "
    "5</td></tr><tr><td>Rents</td><td>$ 7</td></tr></table></td><td>x</td></tr><tr>"
    "<td>After</td><td>y</td></tr></table>"
)


TABLES = [
    table(
        "cell-indic",
        *[
            row
            for name, word in (
                ("hindi", "विद्यालय"),
                ("bengali", "ক্ষমা"),
                ("malayalam", "ക്ലാസ്"),
                ("telugu", "విద్యార్థి"),
            )
            for row in (
                cell(
                    f"cell-indic-{name}",
                    "I",
                    f"a cell of {name.title()} conjuncts (consonant, virama, consonant: one cluster "
                    f"of several letters) written out is found (the early exit counted letters, "
                    f"not the cluster cells)",
                    word,
                    f"<table><tr><th>Name</th></tr><tr><td>{word}</td></tr></table>",
                ),
                cell(
                    f"cell-indic-{name}-heading",
                    "I",
                    "and the same word as the heading over it is found whole (heading and cell "
                    "are one chain equality each)",
                    word,
                    f"<table><tr><th>{word}</th></tr><tr><td>{word}</td></tr></table>",
                    headings=(word,),
                ),
            )
        ],
    ),
    table(
        "cell-nested",
        cell(
            "cell-nested-heading",
            "I",
            "a cell of a nested table is under the headings over the cell that holds the table",
            "Wages",
            NESTED,
            headings=("Income",),
        ),
        cell(
            "cell-nested-heading-other",
            "P",
            "...and not under the headings over another column",
            "Wages",
            NESTED,
            headings=("Costs",),
            why=True,
        ),
        cell(
            "cell-nested-down-edge",
            "I",
            "a nested table ends at its last row: nothing is below its cell (the row of the table "
            "around it is not)",
            "Rents",
            NESTED,
            down=END,
        ),
    ),
    table(
        "cell-ignored",
        cell("cell-match", "I", "the cell as printed", "1,240", A, show=show("A")),
        cell(
            "cell-line",
            "I",
            "one line of a cell (`<br>`)",
            "2024-01",
            "<table><tr><td>2024-01<br>2024-02</td></tr></table>",
        ),
        cell(
            "cell-paragraphs",
            "I",
            "one line of a cell made of `<p>`",
            "2024-01",
            "<table><tr><td><p>2024-01</p><p>2024-02</p></td></tr></table>",
        ),
        cell(
            "cell-list-line",
            "I",
            "one line of a cell made of `<li>`",
            "Medical assistant (7)",
            "<table><tr><td><ul><li>Medical assistant (7)</li><li>Medical technician "
            "(1)</li></ul></td></tr></table>",
        ),
        cell(
            "cell-div-line",
            "I",
            "one line of a cell made of `<div>`",
            "Medical technician (1)",
            "<table><tr><td><div>Medical assistant (7)</div><div>Medical technician "
            "(1)</div></td></tr></table>",
        ),
        cell(
            "cell-math-quantity",
            "I",
            "a math span is read as it renders",
            "Y = 0.26x + 84.30",
            "<table><tr><td>$Y = 0.26x + 84.30$</td></tr></table>",
        ),
        cell(
            "cell-math-spaced-digits",
            "I",
            "in math the blanks between digits do not render",
            "90.8 ± 2.0 (86.3–93.7)",
            "<table><tr><td>$$9 0 . 8 \\pm 2 . 0 \\left( 8 6 . 3 - 9 3 . 7 \\right)$$</td></tr></table>",
        ),
        cell(
            "cell-struck-nested-left",
            "I",
            "a struck run with a nested element is struck whole: the neighbour is the text before it",
            "5",
            '<table><tr><td>ok <span style="text-decoration:line-through"><span>old</span> '
            "junk</span></td><td>5</td></tr></table>",
            left="ok",
        ),
        cell(
            "cell-right-heading",
            "I",
            "the heading cell at the end of the row",
            "1,240",
            "<table><tr><td>1,240</td><th>Total</th></tr></table>",
            right_heading="Total",
        ),
        cell(
            "cell-rtl-reading-order",
            "I",
            "a right-to-left row written in reading order: its first cell is at the right edge",
            "1,240",
            "<table><tr><th>المجموع</th><td>1,240</td><td>٣</td></tr></table>",
            left_heading="المجموع",
        ),
        cell(
            "cell-span-lines-per-column",
            "I",
            "a cell of k lines spanning k columns has line i under column i",
            "1",
            SPAN3,
            headings=["Analysis", "df"],
        ),
        cell(
            "cell-span-lines-whole-span",
            "I",
            "a line of a spanning cell is under the heading that covers the whole span",
            "13.9",
            SPAN3,
            headings=["Analysis"],
        ),
        cell(
            "cell-span-lines-other-column",
            "P",
            "a line of a spanning cell under another column than its own",
            "13.9",
            SPAN3,
            headings=["Analysis", "df"],
        ),
        cell(
            "cell-span-lines-too-many",
            "P",
            "a spanning cell with more lines than columns is under no single column",
            "13.9",
            SPAN4,
            headings=["Analysis", "P-value"],
        ),
        cell(
            "cell-locator-blanks",
            "P",
            "a blank the page leaves out of a relation text is not free: a heading, section, row group or "
            "neighbor is read as a cell claim",
            "5",
            "<table><tr><td>Sample sizeb</td></tr><tr><td>5</td></tr></table>",
            headings=["Sample size b"],
        ),
        cell(
            "cell-locator-blanks-added",
            "P",
            "a blank the page adds to a relation text is not free either",
            "5",
            "<table><tr><td>Sample size b</td></tr><tr><td>5</td></tr></table>",
            up="Sample sizeb",
        ),
        cell(
            "cell-locator-leader",
            "I",
            "a leader run of four dots ending a relation text is layout",
            "5",
            "<table><tr><td>Hettinger....</td><td>5</td></tr></table>",
            left_heading="Hettinger",
        ),
        cell(
            "cell-locator-ellipsis",
            "P",
            "three dots ending a relation text are text, as in a cell claim (four are layout)",
            "5",
            "<table><tr><td>Hettinger...</td><td>5</td></tr></table>",
            left_heading="Hettinger",
        ),
        cell(
            "cell-locator-ellipsis-th",
            "P",
            "the same on a heading cell: three dots ending a relation text are text",
            "5",
            "<table><tr><th>Hettinger...</th><td>5</td></tr></table>",
            left_heading="Hettinger",
        ),
        cell(
            "cell-content-leader",
            "P",
            "a trailing run of three dots in the cell itself is text, as in a relation's text "
            "(chain.md, table_cell.md)",
            "Hettinger",
            "<table><tr><td>Hettinger...</td><td>5</td></tr></table>",
        ),
        cell(
            "cell-content-leader-four",
            "I",
            "a trailing run of four dots in the cell itself is layout, as in a relation's text",
            "Hettinger",
            "<table><tr><td>Hettinger....</td><td>5</td></tr></table>",
        ),
        cell(
            "cell-locator-row-group-3",
            "P",
            "3 dots inside a row group text the gold writes are text: the page without them does not meet it",
            "Smith",
            "<table><tr><td rowspan=2>start Line Regulation end</td><td>Smith</td>"
            "</tr><tr><td>x</td></tr></table>",
            row_groups=["start Line ... Regulation end"],
        ),
        # A spaced letter run is an ordinary word: its case folds at folded
        cell(
            "cell-interior-leader",
            "I",
            "a leader run between two words of a cell is the gold's blank",
            "Line Regulation",
            "<table><tr><td>Line ..... Regulation</td></tr></table>",
        ),
        cell("cell-section", "I", "the section row above", "6", C, section="Cohort 1", show=show("C")),
        cell(
            "cell-section-then-data",
            "P",
            "a row that repeats a value under the section row is a group row: it ends the section above",
            "6",
            C.replace(
                "<td colspan=2>Cohort 1</td>", "<td colspan=2>Cohort 1</td></tr><tr><td>Yes</td><td>Yes</td>"
            ),
            section="Cohort 1",
            show=show(
                "C",
                "<td colspan=2>Cohort 1</td>",
                "<td colspan=2>Cohort 1</td></tr><tr><td>Yes</td><td>Yes</td>",
            ),
            why=True,
        ),
        cell(
            "cell-letter-with-number",
            "I",
            "a letter edit beside a number",
            "Total 1,240",
            "<table><tr><td>Totel 1,240</td></tr></table>",
            md=1,
        ),
        cell(
            "cell-section-repeated",
            "I",
            "a section label written in each cell of its row, not merged",
            "6",
            C.replace("<td colspan=2>Cohort 1</td>", "<td>Cohort 1</td><td>Cohort 1</td>"),
            section="Cohort 1",
            show=show("C", "<td colspan=2>Cohort 1</td>", "<td>Cohort 1</td><td>Cohort 1</td>"),
        ),
        cell(
            "cell-section-footnote-mark",
            "I",
            "a footnote mark glued after a word on a section row is no text, as in a cell claim",
            "6",
            C.replace("<td colspan=2>Cohort 1</td>", "<td colspan=2>Cohort<sup>a</sup> 1</td>"),
            section="Cohort 1",
            show=show("C", "<td colspan=2>Cohort 1</td>", "<td colspan=2>Cohort<sup>a</sup> 1</td>"),
        ),
        cell(
            "cell-row-group-row",
            "I",
            "a group written as a row of its own over its rows is their row group",
            "$200",
            "<table><tr><td>Code</td><td>Fee</td></tr><tr><td colspan=2><b>SERVICE "
            "OVER 400 AMPS</b></td></tr><tr><td>NEWC</td><td>$150</td></tr><tr><td>"
            "NEWD</td><td><b>$200</b></td></tr></table>",
            row_groups=["SERVICE OVER 400 AMPS"],
        ),
        cell(
            "cell-row-group-row-above",
            "P",
            "a group row below the cell is not its row group",
            "$150",
            "<table><tr><td>NEWC</td><td>$150</td></tr><tr><td colspan=2>SERVICE OVER "
            "400 AMPS</td></tr><tr><td>NEWD</td><td>$200</td></tr></table>",
            row_groups=["SERVICE OVER 400 AMPS"],
            why=True,
        ),
        cell(
            "cell-row-group",
            "I",
            "a row-spanning cell to the left",
            "6",
            C,
            row_groups=["Male"],
            show=show("C"),
        ),
        cell(
            "cell-sup",
            "I",
            "a footnote mark in the cell is free (proposition: marks_free)",
            "1,240",
            a("1,240", "1,240<sup>a</sup>"),
            show=show("A", "1,240", "1,240<sup>a</sup>"),
        ),
        cell(
            "cell-bracket",
            "I",
            "a bracketed footnote mark is free (proposition: marks_free)",
            "1,240",
            a("1,240", "1,240 [1]"),
            show=show("A", "1,240", "1,240 [1]"),
        ),
    ),
    table(
        "cell-blind",
        cell(
            "cell-dir-rtl",
            "B",
            "`dir=rtl` changes nothing: roles follow the html's order",
            "5",
            "<table dir='rtl'><tr><th>A</th><td>5</td></tr></table>",
            left_heading="A",
        ),
        cell(
            "cell-any-table",
            "B",
            "a gold with no relations: any cell of any table",
            "2024",
            A,
            show=show("A"),
        ),
        cell(
            "cell-section-repeated-value",
            "B",
            "a test naming the repeated value reads its row as the section: `Yes` passes",
            "6",
            C.replace("<td colspan=2>Cohort 1</td>", "<td>Yes</td><td>Yes</td>"),
            section="Yes",
            show=show("C", "<td colspan=2>Cohort 1</td>", "<td>Yes</td><td>Yes</td>"),
        ),
        cell(
            "cell-headings-td",
            "B",
            "`headings` read any cell above, `<td>` too",
            "1,240",
            "<table><tr><td>Year</td><td>Total</td></tr><tr><td>2024</td><td>1,240</td></tr></table>",
            headings=["Total"],
        ),
    ),
    table(
        "cell-penalized",
        cell(
            "cell-changed",
            "P",
            "a changed character",
            "1,240",
            a("1,240", "1,24"),
            show=show("A", "1,240", "1,24"),
            why=True,
        ),
        cell(
            "cell-stars",
            "P",
            "markdown stars printed in html",
            "1,240",
            a("1,240", "**1,240**"),
            show=show("A", "1,240", "**1,240**"),
        ),
        cell(
            "cell-math-digit",
            "P",
            "a different digit in a math span",
            "90.8",
            "<table><tr><td>$9 1 . 8$</td></tr></table>",
        ),
        cell(
            "cell-right-heading-wrong",
            "P",
            "a wrong right heading",
            "1,240",
            "<table><tr><td>1,240</td><th>Sum</th></tr></table>",
            right_heading="Total",
            why=True,
        ),
        cell(
            "cell-rtl-page-order",
            "P",
            "a right-to-left row copied in page order",
            "1,240",
            "<table><tr><td>٣</td><td>1,240</td><th>المجموع</th></tr></table>",
            left_heading="المجموع",
            why=True,
        ),
        cell(
            "cell-heading-self",
            "I",
            "a heading cell with no other heading on its walk reads the cell at the edge",
            "Male",
            "<table><tr><th>Male</th><td>5</td></tr></table>",
            right_heading="5",
        ),
        cell(
            "cell-heading-span-not-edge",
            "P",
            "a cell over two columns has the headings its lanes reach, not the cells at the end of "
            "its walk: with a written head over each lane, a plain cell at the top is no heading",
            "5",
            "<table><tr><th>A</th><th>B</th></tr><tr><td>z</td><td>x</td></tr><tr><td "
            "colspan=2>5</td></tr></table>",
            top_heading="z",
            why=True,
        ),
        cell(
            "cell-heading-span-reached",
            "I",
            "...and the heading it reaches is the heading",
            "5",
            "<table><tr><th>A</th><td>z</td></tr><tr><td>1</td><td>x</td></tr><tr><td "
            "colspan=2>5</td></tr></table>",
            top_heading="A",
        ),
        cell(
            "cell-edge-self",
            "P",
            "the last cell of a row is not its own right heading",
            "5",
            "<table><tr><td>a</td><td>5</td></tr></table>",
            right_heading="5",
            why=True,
        ),
        cell(
            "cell-heading-own-row",
            "I",
            "a walk stays in the rows of its cell, past a cell that spans rows",
            "5",
            "<table><tr><td>a</td><td rowspan=2>m</td><th>H</th></tr><tr><td>5</td><td>z</td></tr></table>",
            right_heading="z",
        ),
        cell(
            "cell-neighbour-line",
            "I",
            "a neighbor matches by one of its lines (`<br>`)",
            "1.8",
            "<table><tr><td>5<br>50</td></tr><tr><td>1.8</td></tr></table>",
            up="50",
        ),
        cell(
            "cell-neighbour-line-aligned",
            "I",
            "a multi-line cell reads the neighbor's line beside it",
            "A",
            "<table><tr><td>A<br>B</td><td>5<br>50</td></tr></table>",
            right="5",
        ),
        cell(
            "cell-neighbour-line-touching",
            "I",
            "a multi-line cell's last line reads the first line below it",
            "B",
            "<table><tr><td>A<br>B</td></tr><tr><td>5<br>50</td></tr></table>",
            down="5",
        ),
        cell(
            "cell-neighbour-line-two-away",
            "P",
            "a single line two lines away from the cell",
            "1.8",
            "<table><tr><td>5<br>50</td></tr><tr><td>1.8</td></tr></table>",
            up="5",
        ),
        cell(
            "cell-digit",
            "P",
            "with an edit to spend, a changed digit",
            "1,240",
            A.replace("1,240", "1,241"),
            md=1,
            show=show("A", "1,240", "1,241"),
        ),
        cell(
            "cell-digit-moved",
            "P",
            "digits transposed",
            "1,240",
            A.replace("1,240", "1,420"),
            md=2,
            show=show("A", "1,240", "1,420"),
        ),
        cell(
            "cell-digit-neighbor",
            "P",
            "a changed digit in a neighbor",
            "1,300",
            A.replace("1,240", "1,241"),
            md=1,
            up="1,240",
            show=show("A", "1,240", "1,241"),
            why=True,
        ),
        cell(
            "cell-sign-lost", "P", "a lost minus sign", "-4.8", "<table><tr><td>4.8</td></tr></table>", md=1
        ),
        cell(
            "cell-sign-added", "P", "a minus sign added", "4.8", "<table><tr><td>-4.8</td></tr></table>", md=1
        ),
        cell(
            "cell-accounting-brackets",
            "B",
            "brackets round a number are no sign: a budget pays for the pair",
            "(1,234)",
            "<table><tr><td>1,234</td></tr></table>",
            md=2,
        ),
        cell(
            "cell-section-data-row",
            "P",
            "a row that repeats a value is a group row, not the named section",
            "6",
            C.replace("<td colspan=2>Cohort 1</td>", "<td>Yes</td><td>Yes</td>"),
            section="Cohort 1",
            show=show("C", "<td colspan=2>Cohort 1</td>", "<td>Yes</td><td>Yes</td>"),
            why=True,
        ),
        cell(
            "cell-no-table",
            "P",
            "pipes in a paragraph are not a table",
            "1,240",
            "<p>| 2024 | 1,240 |</p>",
            why=True,
        ),
        cell(
            "cell-compound",
            "I",
            "hyphenated compound broken at a line end",
            "self-aware",
            "<table><tr><td>self- aware</td></tr></table>",
        ),
        cell(
            "cell-insertions",
            "P",
            "each extra character costs a whole edit (proposition: N1)",
            "abcdefghij",
            "<table><tr><td>abcdefghijkl</td></tr></table>",
            md=1,
        ),
        cell(
            "cell-short",
            "P",
            "a short gold: two extra characters are two edits (proposition: N1)",
            "ab",
            "<table><tr><td>abcd</td></tr></table>",
            md=1,
        ),
        cell(
            "cell-locator-letter",
            "P",
            "a relation text with a changed letter",
            "5",
            "<table><tr><td>R value</td></tr><tr><td>5</td></tr></table>",
            headings=["P value"],
            why=True,
        ),
        cell(
            "cell-locator-raised-other-digit",
            "P",
            "a superscript digit that is another digit than the gold's heading digit fails",
            "5",
            "<table><tr><th>Alleles (bp)<sup>2</sup></th></tr><tr><td>5</td></tr></table>",
            headings=["Alleles (bp) 1"],
            why=True,
        ),
        cell(
            "cell-locator-two-dots",
            "P",
            "two dots ending a relation text are text: only a run of four or more is a leader",
            "5",
            "<table><tr><td>Hettinger..</td><td>5</td></tr></table>",
            left_heading="Hettinger",
            why=True,
        ),
        cell(
            "cell-locator-digit-gap",
            "P",
            "a blank between two digits of a relation text stays exact (proposition: digit_runs)",
            "5",
            "<table><tr><td>1020</td></tr><tr><td>5</td></tr></table>",
            headings=["10 20"],
            why=True,
        ),
        cell(
            "cell-locator-digit-letter",
            "P",
            "a blank between a number and its letters of a relation text is not free: `Stage 1 Pre-Op` is "
            "not `Stage 1Pre-Op` (proposition: a relation text is read as a cell claim)",
            "5",
            "<table><tr><td>Stage 1Pre-Op</td></tr><tr><td>5</td></tr></table>",
            headings=["Stage 1 Pre-Op"],
        ),
        cell(
            "cell-pivot-blank",
            "P",
            "the cell keeps its blanks, and so does a relation text (the same matcher)",
            "Sample size b",
            "<table><tr><td>Sample sizeb</td></tr></table>",
        ),
    ),
]


def t(*rows: str) -> str:
    """A table of body rows, each a string of cells."""
    return "<table>" + "".join(f"<tr>{r}</tr>" for r in rows) + "</table>"


TQ = t(
    "<th>Item</th><th>Q1</th><th>Q2</th>",
    "<td>Rent</td><td>100</td><td></td>",
    "<td>Fuel</td><td>70</td><td>80</td>",
)
FIXTURES["table-t"] = TQ
TE = [
    table(
        "cell-empty-end",
        cell(
            "cell-empty-image",
            "P",
            "an image with no alt text is not blank",
            "100",
            TQ.replace("<td></td>", "<td><img src='a.png'></td>"),
            right=EMPTY,
            show="T[`<td></td>` → `<td><img src='a.png'></td>`]",
            why=True,
        ),
        cell(
            "cell-end-image",
            "P",
            "an image in a row below is not blank",
            "70",
            TQ.replace("</table>", "<tr><td></td><td><img alt=''></td><td></td></tr></table>"),
            down=END,
            show="T + a row holding `<img alt=''>`",
            why=True,
        ),
        cell(
            "cell-empty-header",
            "P",
            "a merged heading is not a heading beside empty cells",
            "Group",
            "<table><tr><th colspan=2>Group</th></tr><tr><td>5</td><td>6</td></tr></table>",
            right=EMPTY,
            why=True,
        ),
        cell(
            "cell-empty-header-flat",
            "I",
            "a heading beside an empty cell",
            "Group",
            "<table><tr><th>Group</th><th></th></tr><tr><td>5</td><td>6</td></tr></table>",
            right=EMPTY,
        ),
        cell(
            "cell-end-invented-row",
            "P",
            "an invented row",
            "70",
            TQ.replace("</table>", "<tr><td>Tax</td><td>9</td><td>8</td></tr></table>"),
            down=END,
            show="T + a row `Tax 9 8`",
            why=True,
        ),
        cell(
            "cell-end-invented-column",
            "P",
            "an invented column",
            "80",
            TQ.replace("<td>80</td>", "<td>80</td><td>x</td>"),
            right=END,
            show="T + a column holding `x`",
            why=True,
        ),
        cell(
            "cell-empty-twice",
            "P",
            "the table written twice, a value in one copy: every matching cell must be empty beside it",
            "100",
            TQ + TQ.replace("<td></td>", "<td>200</td>"),
            right=EMPTY,
            show="T + T[`<td></td>` → `<td>200</td>`]",
            why=True,
        ),
        cell(
            "cell-empty-second-line",
            "P",
            "a second line in the anchor's cell",
            "100",
            TQ.replace("<td>100</td>", "<td>100<br>200</td>"),
            right=EMPTY,
            show="T[`<td>100</td>` → `<td>100<br>200</td>`]",
            why=True,
        ),
        cell(
            "cell-end-next-table",
            "I",
            "a headerless table of the same width right after the table is another table",
            "70",
            TQ + "<table><tr><td>Tax</td><td>9</td><td>8</td></tr></table>",
            down=END,
            show="T + a table `Tax 9 8`",
        ),
        cell(
            "cell-end-repeated-header",
            "I",
            "a table right after it that prints the header again is another table",
            "70",
            TQ + "<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr><tr><td>Tax</td><td>"
            "9</td><td>8</td></tr></table>",
            down=END,
            show="T + a table with T's header and a row `Tax 9 8`",
        ),
        cell(
            "cell-end-twice",
            "I",
            "the table written twice: each copy ends",
            "70",
            TQ + TQ,
            down=END,
            show="T + T",
        ),
        cell(
            "cell-end-wrapped",
            "I",
            "a headerless table in the next `<div>` is another table",
            "70",
            "<div>" + TQ + "</div><div><table><tr><td>Tax</td><td>9</td><td>8</td></tr></table></div>",
            down=END,
            show="T in a div + a div with a table `Tax 9 8`",
        ),
        cell(
            "cell-end-other-header",
            "I",
            "a table with a header of its own is another table",
            "70",
            TQ + "<table><tr><th>Cost</th><th>Q3</th><th>Q4</th></tr><tr><td>Tax</td><td>"
            "9</td><td>8</td></tr></table>",
            down=END,
            show="T + a table with another header",
        ),
        cell(
            "cell-end-text-between",
            "I",
            "text between the tables: another table",
            "70",
            TQ + "<p>Note.</p><table><tr><td>Tax</td><td>9</td><td>8</td></tr></table>",
            down=END,
            show="T + a paragraph + a table `Tax 9 8`",
        ),
    ),
]

TABLES += TE
