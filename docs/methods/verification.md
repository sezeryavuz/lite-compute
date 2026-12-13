# Independent comparisons

Freeze references before testing a kernel. Acceptance for real numbers is absolute error
≤ 1e-12 + 1e-10 |reference|, including interval endpoints and residuals. For p below
1e-8 compare log tails with absolute tolerance 1e-6. Never equate underflow to zero.
Exact strings, membership, definedness, warnings and identities require equality.
The exceptions in [strd.json](../../tests/science/strd.json) cover NumAcc4 mean and
SD, Longley coefficients (multiply coefRel by max(1, |reference|)) and AtmWtAg F.
Use all six Longley regressors with an intercept. Read the response first for both
regression files. Fetch original data separately from [NIST](https://www.itl.nist.gov/div898/strd/).
We distribute numerical targets and file hashes only. Check current reuse rights
before sharing any inputs. No NIST endorsement is implied.

Run `python3 tests/science/independent.py` and compare the committed R output using
`tests/science/reference.sh`. The R build uses OpenBLAS on Linux arm64, potentially
sharing low-level routines with SciPy. Use orthogonality as an additional check.
For the eight evenly repeated factorial triples the design Gram matrix is 120000 I
and each residual is ±1, orthogonal to each design column. SSE is 120000 and
total SS is 1680000. Each slope has SE 1/√119997. An eight-unit increase in the
last response adds 8/120000 to all three estimates. These are deterministic software
tests. The generated residuals supply no independent experimental evidence.

For the assay, compute arm means 13 and 11, sample variances 2 and 1. Thus the
contrast has variance 5/6 and Satterthwaite df 5. The pooled alternative uses 14/15.
A failed reference stays visible and blocks clearance until independently resolved.
An independent scientist must still reproduce and sign the evidence.
