# Vendored KaTeX bundle

`katex.js` is KaTeX 0.16.22 (MIT, see `LICENSE`), run in QuickJS by `math/_pykatex/`. `mhchem.js` is KaTeX's own `contrib/mhchem` of the same version (0.16.22, MIT, unpatched), loaded after the bundle, which defines `\ce` and `\pu`; the reader reads what it draws.

## Patches

Each patch is a change to the upstream bundle. Replacing the bundle needs each one reapplied;
`tests/math/test_katex_bundle_patches.py` fails if one is missing.

1. `\cfrac` takes amsmath's optional alignment argument (`\cfrac[l]{1}{2}`, `[r]`, `[c]`), which it reads and
   ignores, as LaTeX draws the fraction the same either way. Upstream rejects the argument, and the scorer
   used to strip it from the source with a regex before rendering.

   ```diff
   -  props: { numArgs: 2 },
   +  props: { numArgs: 2, numOptionalArgs: 1 },
   ```
   (the handler is unchanged: the optional argument arrives in a separate `optArgs` list)
