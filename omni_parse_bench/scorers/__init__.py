"""The scorers. Each owns the shape of the gold it reads; opb has one:

    unit_tests    yes/no tests on single pages: what Omni Parse Bench publishes

Code a scorer of your own can share is at the package's top: `reading` (the HTML reader, `views`,
`normalize`, `fold`, `markdown`), `chain` (the normalizer chain and its distance), `tables`, `equations`,
the math and quantity readers, `marks`, `policy` and `vocab`.
"""
