# Licenses

Each file here is one source of the dataset's pages: its license, where it comes from, which suites
it covers, and the credit it requires. Per-page source records are the CSV files.

Each source's license, and the credit it requires, is a file in `licenses/`; each PubMed Central
article's credit is a row of `licenses/pmc_articles.csv`.

The pages are public documents, pages of public datasets, and copies of them we filled in or rebuilt. A dataset's license
covers what its makers could license; the documents it collected keep their owners' rights, and are
credited here to their source. Pages whose own license forbids redistribution or commercial use (a
PubMed Central article under CC BY-NC, for one) are left out. Two sources ask for non-commercial use
and are kept, as fair use, with our reasons in their files: the Ohio Department of Transportation
drawings (`ohio-dot-LICENSE.txt`), and the three Copiste d'un jour pages, whose writers consented to
non-commercial use (`htr-united-LICENSE.txt`).

The tests, and what we added to pages (form fills, handwriting), are Datalab's, under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/legalcode), except where the source license requires
different terms (474 pages below, plus the three Copiste d'un jour pages). Tests converted from
olmOCR-bench and fr-bench-pdf2md keep their licenses (ODC-BY 1.0 and MIT). Tests derived from
CC BY-SA 4.0 sources are CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/legalcode):
`multiling_retypeset` (100 pages: `wikipedia-retypeset` 52, `zh-wiki-retypeset` 48),
`multiling_wikisource` (99 pages), `books_math` / `wikisource-math` (120 pages), `blank_pages` /
`datalab-blank-expand` (67 of 81 pages), and `handwriting_samples` / `bsc-medieval-charters`
(1 page), plus the tests on the three Copiste d'un jour pages in `handwriting_samples` /
`htr-united`, which quote French Wikipedia (`htr-united-LICENSE.txt`). Tests derived from
`impact-bhl` are CC BY 3.0 (https://creativecommons.org/licenses/by/3.0/legalcode): `books_bhl`
(82 pages) and `blank_pages` (5 pages) — 87 pages total. (Per-source details and any additional
page-level licenses such as CC BY 2.0/2.5/3.0/4.0, CC0 1.0, OGL-3.0, Etalab Open Licence 2.0,
Destatis attribution, Apache-2.0, public domain, and per-owner terms are listed in the table below
and in `licenses/`.)

If you hold rights in a page and want it removed, open an issue at
https://github.com/datalab-to/omni_parse_bench/issues.

### Third-party documents

This release includes third-party documents redistributed for non-commercial research evaluation
alongside the benchmark's tests: **RealDoc-Bench** (`realdoc_pdfs`, 155 pages; `realdoc_pages`,
121 pages — upstream `Extend-AI/RealDoc-Bench`, whose `docs/` folder is excluded from its CC BY 4.0
dataset license; `per-owner`), **FinePDFs** (`multiling_finepdfs`, 157 pages — upstream
`HuggingFaceFW/finepdfs`, which distributes extracted text and URLs under ODC-BY 1.0 rather than
the raw PDFs; `per-owner`), **DocumentCloud** (`forms_documentcloud`, 46 pages — unlicensed
documents archived via Internet Archive; `per-owner`), and 4 pages of **David Hilbert's *Gesammelte
Abhandlungen*, Bd. 1** (Springer, 1932; `books_math` / `wikisource-math`, tagged `PD-US` on
Wikimedia Commons and public domain in Germany/EU since 2014, with underlying papers originally
published 1893–1900; noted as a US URAA edge case for the 1932 edition). All such documents remain
the property of their respective owners and are included for non-commercial research evaluation;
their rotated or degraded copies appear in `rotation_skew` and `synth_copies`. For takedown
requests, contact `support@datalab.to` or open an issue at
https://github.com/datalab-to/omni_parse_bench/issues.

The scorer and harness are Apache 2.0.

| suite | pages | sources (license) | file |
|---|---:|---|---|
| blank_pages | 248 | bhl (public-domain), datalab-baseline-blank (CC-BY-4.0), datalab-blank-expand (CC-BY-4.0/CC-BY-SA-4.0), impact-bhl (CC-BY-3.0), internet-archive-pulp (public-domain), nara-pension-files (public-domain) | `bhl-LICENSE.txt`, `datalab-baseline-blank-LICENSE.txt`, `datalab-blank-expand-LICENSE.txt`, `impact-bhl-LICENSE.txt`, `internet-archive-pulp-LICENSE.txt`, `nara-pension-files-LICENSE.txt` |
| books_bhl | 199 | bhl (CC-BY-3.0/CC-BY-4.0/public-domain), impact-bhl (CC-BY-3.0) | `bhl-LICENSE.txt`, `impact-bhl-LICENSE.txt` |
| books_math | 150 | gutenberg-dp-math (public-domain), wikisource-math (CC-BY-SA-4.0) | `gutenberg-dp-math-LICENSE.txt`, `wikisource-math-LICENSE.txt` |
| docparsing_images | 119 | docparsingbench (ODC-BY-1.0) | `docparsingbench-LICENSE.txt` |
| forms_documentcloud | 46 | documentcloud (per-owner) | `documentcloud-LICENSE.txt` |
| forms_filled | 106 | forms-Bundesagentur-fuer-Arbeit (see-licence-file), forms-Bundesministerium-fuer-Inneres (see-licence-file), forms-CMS (statute), forms-DOL-EBSA (statute), forms-DOL-ETA (statute), forms-DOL-OWCP (statute), forms-DOL-WHD (statute), forms-Department-of-Home-Affairs (open_licence), forms-FAA (statute), forms-FCC (statute), forms-FDA (public_domain), forms-FDIC (statute), forms-FEMA (statute), forms-Familienkasse-Bundesagentur-fuer-Arbeit (see-licence-file), forms-GSA (statute), forms-HUD (statute), forms-IRS (statute), forms-Magyar-Nemzeti-Bank-MNB (see-licence-file), forms-NLRB (statute), forms-NTSB (statute), forms-SBA (statute), forms-USCIS (statute), forms-VA (statute) | `forms-Bundesagentur-fuer-Arbeit-LICENSE.txt`, `forms-Bundesministerium-fuer-Inneres-LICENSE.txt`, `forms-CMS-LICENSE.txt`, `forms-DOL-EBSA-LICENSE.txt`, `forms-DOL-ETA-LICENSE.txt`, `forms-DOL-OWCP-LICENSE.txt`, `forms-DOL-WHD-LICENSE.txt`, `forms-Department-of-Home-Affairs-LICENSE.txt`, `forms-FAA-LICENSE.txt`, `forms-FCC-LICENSE.txt`, `forms-FDA-LICENSE.txt`, `forms-FDIC-LICENSE.txt`, `forms-FEMA-LICENSE.txt`, `forms-Familienkasse-Bundesagentur-fuer-Arbeit-LICENSE.txt`, `forms-GSA-LICENSE.txt`, `forms-HUD-LICENSE.txt`, `forms-IRS-LICENSE.txt`, `forms-Magyar-Nemzeti-Bank-MNB-LICENSE.txt`, `forms-NLRB-LICENSE.txt`, `forms-NTSB-LICENSE.txt`, `forms-SBA-LICENSE.txt`, `forms-USCIS-LICENSE.txt`, `forms-VA-LICENSE.txt` |
| frbench_handwriting | 29 | fr-bench-pdf2md (MIT) | `fr-bench-pdf2md-LICENSE.txt` |
| handwriting_samples | 50 | bressay (cc-by-4.0), bsc-medieval-charters (cc-by-sa-4.0), finnish-court-records (cc-by-4.0), goettingen-sub (Public Domain Mark 1.0), htr-united (CC-BY-4.0), loc-catt-papers (public-domain), m-popp (cc-by-4.0), nara-pension-files (public-domain), nls-marjory-fleming (free-of-known-copyright), norhand (cc-by-4.0) | `bressay-LICENSE.txt`, `bsc-medieval-charters-LICENSE.txt`, `finnish-court-records-LICENSE.txt`, `goettingen-sub-LICENSE.txt`, `htr-united-LICENSE.txt`, `loc-catt-papers-LICENSE.txt`, `m-popp-LICENSE.txt`, `nara-pension-files-LICENSE.txt`, `nls-marjory-fleming-LICENSE.txt`, `norhand-LICENSE.txt` |
| large_format | 50 | census-reference-maps (US-government-work), ohio-dot (ODOT-terms), usgs-sim (US-government-work), usgs-us-topo (US-government-work) | `census-reference-maps-LICENSE.txt`, `ohio-dot-LICENSE.txt`, `usgs-sim-LICENSE.txt`, `usgs-us-topo-LICENSE.txt` |
| multiling_finepdfs | 157 | finepdfs (per-owner) | `finepdfs-LICENSE.txt` |
| multiling_retypeset | 100 | wikipedia-retypeset (cc-by-sa-4.0), zh-wiki-retypeset (CC-BY-SA-4.0) | `wikipedia-retypeset-LICENSE.txt`, `zh-wiki-retypeset-LICENSE.txt` |
| multiling_wikisource | 99 | wikisource (cc-by-sa-4.0) | `wikisource-LICENSE.txt` |
| newspapers | 30 | europeana-newspapers (CC0-1.0), loc-chronicling-america (public-domain), newseye-austrian (CC-BY-4.0), sprakbanken-newspapers (CC-BY-4.0) | `europeana-newspapers-LICENSE.txt`, `loc-chronicling-america-LICENSE.txt`, `newseye-austrian-LICENSE.txt`, `sprakbanken-newspapers-LICENSE.txt` |
| numbers_gov | 148 | california-dof (public-domain), destatis (Destatis-attribution), ec-dg-ecfin (CC-BY-4.0), eurostat (CC-BY-4.0), insee (Etalab-Open-Licence-2.0), rba (CC-BY-4.0), uk-ogl (OGL-3.0), us-gov-statistics (public-domain) | `california-dof-LICENSE.txt`, `destatis-LICENSE.txt`, `ec-dg-ecfin-LICENSE.txt`, `eurostat-LICENSE.txt`, `insee-LICENSE.txt`, `rba-LICENSE.txt`, `uk-ogl-LICENSE.txt`, `us-gov-statistics-LICENSE.txt` |
| numbers_records | 150 | american-ephemeris (public-domain), climatological-data (public-domain), function-tables (public-domain), nbs-conversion-tables (public-domain), star-catalogues (public-domain), usgs-water-supply-papers (public-domain), usno-nautical-almanac (public-domain), uspto-patents (public-domain) | `american-ephemeris-LICENSE.txt`, `climatological-data-LICENSE.txt`, `function-tables-LICENSE.txt`, `nbs-conversion-tables-LICENSE.txt`, `star-catalogues-LICENSE.txt`, `usgs-water-supply-papers-LICENSE.txt`, `usno-nautical-almanac-LICENSE.txt`, `uspto-patents-LICENSE.txt` |
| olmo_arxiv_math | 514 | olmocr-bench (ODC-BY-1.0) | `olmocr-bench-LICENSE.txt` |
| olmo_long_tiny_text | 47 | olmocr-bench (ODC-BY-1.0) | `olmocr-bench-LICENSE.txt` |
| olmo_multi_column | 137 | olmocr-bench (ODC-BY-1.0) | `olmocr-bench-LICENSE.txt` |
| olmo_old_scans | 95 | olmocr-bench (ODC-BY-1.0) | `olmocr-bench-LICENSE.txt` |
| olmo_old_scans_math | 36 | olmocr-bench (ODC-BY-1.0) | `olmocr-bench-LICENSE.txt` |
| olmo_table_tests | 145 | olmocr-bench (ODC-BY-1.0) | `olmocr-bench-LICENSE.txt` |
| parsebench_docs | 130 | parsebench (Apache-2.0) | `parsebench-LICENSE.txt` |
| realdoc_pages | 121 | realdoc-bench (per-owner) | `realdoc-bench-LICENSE.txt` |
| realdoc_pdfs | 155 | realdoc-bench (per-owner) | `realdoc-bench-LICENSE.txt` |
| rotation_skew | 218 | rotation-skew (Apache-2.0/CC-BY-2.0/CC-BY-2.5/CC-BY-3.0/CC-BY-4.0/inherited/per-owner) | `rotation-skew-LICENSE.txt` |
| synth_copies | 491 | synth-copies (inherited) | `synth-copies-LICENSE.txt` |
| synth_exact | 186 | synthetic-exact-synth (cc0-1.0) | `synthetic-exact-synth-LICENSE.txt` |
| tables_derived | 526 | pmc (CC-BY/CC-BY-2.0/CC-BY-2.5/CC-BY-3.0/CC-BY-4.0/CC0-1.0/public-domain) | `pmc-LICENSE.txt` |
| tiny_plans | 50 | caltrans-standard-plans (State-of-California-public-domain), faa-dtpp (US-government-work), loc-habs-haer-hals (LoC-no-known-restrictions), navfac-wbdg (US-government-work), ohio-dot (ODOT-terms) | `caltrans-standard-plans-LICENSE.txt`, `faa-dtpp-LICENSE.txt`, `loc-habs-haer-hals-LICENSE.txt`, `navfac-wbdg-LICENSE.txt`, `ohio-dot-LICENSE.txt` |

