"""Cases for docs/scoring/figure_text.md."""

from cases import absent, figure_text, latex, table, text

R = "Revenue 2024: 12.5M"

TABLES = [
    table(
        "figure-text-ignored",
        figure_text(
            "ft-alt-struck-overlay",
            "I",
            "a letter drawn with a strike overlay (U+0336) in the alt text is struck, and optional",
            "Smith and Jones",
            '<img alt="Smith o\u0336l\u0336d\u0336 and Jones">',
        ),
        figure_text(
            "ft-alt-struck-overlay-text",
            "I",
            "the struck letters read as plain letters too",
            "Smith old and Jones",
            '<img alt="Smith o\u0336l\u0336d\u0336 and Jones">',
        ),
        figure_text(
            "ft-alt-latex-root",
            "I",
            "an equation the alt text writes as text is read as a caption's text is (a root)",
            r"\sqrt{2}",
            '<img alt="\u221a2">',
            latex=True,
        ),
        figure_text(
            "ft-alt-latex-script",
            "I",
            "a script written superscript in the alt text",
            "x^2",
            '<img alt="x\u00b2">',
            latex=True,
        ),
        figure_text(
            "ft-alt-latex-other",
            "P",
            "another root in the alt text",
            r"\sqrt{2}",
            '<img alt="\u221a3">',
            latex=True,
        ),
        figure_text(
            "ft-alt-number-struck-digit",
            "I",
            "a number whose one digit is drawn with a strike overlay in the alt text, the digit out",
            "1234",
            '<img alt="val 129\u033634">',
            number=True,
        ),
        figure_text("ft-alt", "I", "the text is the alt text of an image", R, f'<p>Chart</p><img alt="{R}">'),
        figure_text("ft-page-text", "I", "the same text written as page text", R, f"<p>Chart</p><p>{R}</p>"),
        figure_text("ft-both", "I", "in the alt text and in the page text", R, f'<p>{R}</p><img alt="{R}">'),
        figure_text(
            "ft-markdown-alt",
            "I",
            "the alt text of a markdown output's image (converted to html first)",
            R,
            f"![{R}](chart.png)",
            from_markdown=True,
        ),
        figure_text(
            "ft-folded",
            "I",
            "case, spacing and typography, as for `present`",
            R,
            '<img alt="REVENUE  2024:   12.5M">',
        ),
        figure_text(
            "ft-within-budget", "I", "an edit inside the budget", R, '<img alt="Revenua 2024: 12.5M">', md=1
        ),
        figure_text(
            "ft-number",
            "I",
            "a number in the alt text",
            "12.5M",
            '<img alt="Revenue 2024: 12.5M">',
            number=True,
        ),
        figure_text(
            "ft-exact-case", "I", "the case as it is, with `exact_case`", R, f'<img alt="{R}">', exact=True
        ),
        figure_text(
            "ft-latex-alt",
            "I",
            "a LaTeX equation written in the alt text",
            r"\alpha^2+\beta^2",
            r'<img alt="$\alpha^2+\beta^2$">',
            latex=True,
        ),
        figure_text(
            "ft-latex-page",
            "I",
            "the same equation written on the page",
            r"\alpha^2+\beta^2",
            r"<p>$\alpha^2+\beta^2$</p>",
            latex=True,
        ),
        figure_text(
            "ft-in-a-longer-alt",
            "I",
            "the text inside a longer description",
            R,
            '<img alt="A bar chart. Revenue 2024: 12.5M, up 3%.">',
        ),
    ),
    table(
        "figure-text-blind",
        absent(
            "ft-absent-in-alt",
            "B",
            "an absent test passes on a page whose alt text holds the reading it forbids: alt "
            "text is not read",
            "Revenue 2024: 12.9M",
            '<p>Chart</p><img alt="Revenue 2024: 12.9M">',
        ),
    ),
    table(
        "figure-text-penalized",
        figure_text(
            "ft-neither",
            "P",
            "the text is in neither the alt nor the page",
            R,
            "<p>Chart</p><img alt='a chart'>",
            why=True,
        ),
        figure_text(
            "ft-wrong-digit",
            "P",
            "a digit is wrong in the alt text",
            R,
            '<img alt="Revenue 2024: 12.6M">',
            why=True,
        ),
        figure_text(
            "ft-wrong-letter",
            "P",
            "a letter is wrong, with no budget",
            R,
            '<img alt="Revenue 2O24: 12.5M">',
            why=True,
        ),
        figure_text(
            "ft-number-wrong",
            "P",
            "a different number in the alt text",
            "12.5M",
            '<img alt="Revenue 2024: 13.5M">',
            number=True,
            why=True,
        ),
        figure_text(
            "ft-exact-case-changed",
            "P",
            "a case change in the alt text, with `exact_case`",
            R,
            f'<img alt="{R.upper()}">',
            exact=True,
            why=True,
        ),
        figure_text(
            "ft-latex-wrong",
            "P",
            "a different equation in the alt text",
            r"\alpha^2+\beta^2",
            r'<img alt="$\alpha^2+\beta^3$">',
            latex=True,
            why=True,
        ),
        figure_text("ft-blank-alt", "P", "an empty alt text", R, '<img alt="">', why=True),
        figure_text(
            "ft-hidden-image", "P", "an image the page hides", R, f'<img alt="{R}" hidden>', why=True
        ),
        latex(
            "ft-present-latex-no-alt",
            "P",
            "`present` on the same equation in an alt only: it does not read alt text",
            r"\alpha^2+\beta^2",
            r'<img alt="$\alpha^2+\beta^2$">',
            why=True,
        ),
        text(
            "ft-present-no-alt",
            "P",
            "`present` on the same alt-only page: it does not read alt text",
            R,
            f'<p>Chart</p><img alt="{R}">',
            why=True,
        ),
    ),
]
