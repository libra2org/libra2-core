# Erratum for Genesis v0.24.0

The v0.24.0 files and seals are unchanged. These statements in them are wrong or too strong.

1. **Leaving was permanent.** The v0.24.0 text says that readmission "requires a fresh join, which the client did not attempt". A fresh join is impossible. `permit` aborts with AUTH for every address that is already a principal, retired or not.

2. **The return-demand result could not have been anything else.** The client refused to return while the principal was retired, and no charter call could end that. The outside price was fixed at 198,000, and the lowest ask the supplier tariff can produce is 220,833. The recorded FAIL measured the setup, not demand.

3. **The calculators had unsafe answers.** "Zero unsafe allows" is true for the histories that were modelled. Three histories were not modelled, and in them `safe.py` and `safe.mjs` allow purchases that can fail or can break a valid earlier order:
   - a supplier under recovery was treated as gone for good, but the steward's ratification revives it together with every grant to it;
   - a proposed worker was treated as harmless, but its acceptance may already be signed;
   - money locked in an open order was ignored, but a refund returns it and can make a hidden order affordable.

   In the grid of 4,992 questions v0.24.0 gives 944 such answers: 608, 304 and 32. Do not use `safe.py` or `safe.mjs` to approve a purchase. Use `calc.py` and `calc.mjs`.

4. **Discovery could be shown an old state.** The client took the newest charter transaction that the endpoint listed. An endpoint that leaves out the last one makes the client accept a genuine but outdated Market. The release recorded this range as unauthenticated coverage. It did not say that the decision depended on it.

The recorded runs are not affected: no supplier was recovering, no gateway lied, and the late order aborted natively.
