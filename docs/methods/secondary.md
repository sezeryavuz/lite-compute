# Independent numerical checks

All files on this page are development inputs. Acquire packages separately
on a trusted machine. No R package, statsmodels code or compiled extension
from this environment belongs in a LiteCompute runtime or study archive.

## Recreate the R checks

Use the digest from [secondary.sh](../../tests/science/secondary.sh) for
the verification container. Review the [six archive digests](../../tests/science/r-packages.sha256).
The original check compared each source archive from CRAN and its cloud
mirror, verified CRAN's package index and recorded SHA-256 locally. Only
the named dependency archives and the verification script enter the
disconnected build. This requires Docker and an available standard image.

```sh
docker pull rocker/r-ver:4.6.2@sha256:b344cf44c8cfb787d9e091cb88a9694fbc771e7600edaa7b545030babfc05bf3
python3 -B tests/science/prepare_reference.py build/secondary > /dev/null
LC_OFFLINE=1 sh tests/science/secondary.sh > build/observed.tsv
diff -u tests/science/secondary.tsv build/observed.tsv
python3 -IB tests/science/conditional.py | cmp - tests/science/conditional.tsv
```

The frozen run used Linux arm64, R 4.6.2, MASS 7.3-66 and lattice 0.23-1.
Inspect any change in the recorded bytes. For a numerical comparison
apply the [predeclared tolerances](verification.md). Record the exact
hardware, BLAS, build and differences. Do not replace a target with output
from the tested program.

The [script](../../tests/science/secondary.R) computes a signed 20% trimmed
contrast, its absolute test statistic, degrees of freedom and both interval
endpoints using [WRS2](https://search.r-project.org/CRAN/refmans/WRS2/html/yuen.html).
The positive case has unequal sample sizes and extreme observations.
The robust covariance check uses [sandwich](https://sandwich.r-forge.r-project.org/reference/vcovHC.html)
on an intercept and slope, then an expanded design with a factor, square and
interaction. Standard errors for the same terms must also agree with the
direct QR calculation for the simple design and [statsmodels HC3](https://www.statsmodels.org/stable/generated/statsmodels.regression.linear_model.OLSResults.HC3_se.html).

## Recreate the second regression calculation

This optional cross-check uses a separate CPython 3.13 package directory on
macOS arm64. It never imports application modules. Use an isolated pip and
the bundled interpreter from a reviewed build. Preserve the lock file.
The two Python calculations can share low-level linear algebra. The
separate R script and the algebraic factorial check still apply.

```sh
python3 -m pip --isolated install --only-binary=:all: --no-deps --ignore-installed \
  --require-hashes --no-compile --platform macosx_14_0_arm64 --python-version 3.13 \
  --target build/independent -r tests/science/independent-macos-arm64.txt
build/darwin-arm64/python/bin/python3 -IB tests/science/check_hc3.py build/independent
python3 -B tests/contract/secondary.py ./litecompute
```

The last command exercises the public API against the frozen references.
It requires only the ordinary build.

## Conditional odds

With the row and column totals fixed, assign mass proportional to
`choose(c₁, k) × choose(c₂, r₁ − k) × θᵏ` to the first cell k.
Here c₁ and c₂ are column totals and r₁ is the first row total.
At θ = 1 add the probabilities of all tables no more probable than
the observed table. The conditional likelihood estimate solves
E(k) = observed. The lower and upper odds bounds solve upper and lower
inclusive tail probabilities of 0.025 respectively. At a support
boundary one bound and the estimate may be zero or infinite.

The [integer polynomial check](../../tests/science/conditional.py)
uses 80 decimal digits, 200 bisections and a final bracket width
below 1e-48. The R script uses log masses from `dhyper`, normalizes
at each log odds and calls `uniroot` with tolerance 1e-14. The
[fixed-margin test](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/fisher.test.html)
supplies the R probability. Compare the two independent solutions
for every finite endpoint and require identical boundary classifications.

For counts (1, 9) and (11, 3), the p-value is 41/14858. The conditional
odds estimate is about 0.03720908483238119. A diagnostic invocation of
R 4.6.2 `fisher.test` also returned 0.03723311725097918 for the estimate
and limits 0.0006438283883652947 and 0.425884038115077. Its internal
root calls use the default `uniroot` tolerance, the fourth root of machine
epsilon, about 0.000122. The difference from the two high-precision
solutions exceeds our acceptance tolerance. Preserve this difference for
review. The numerical targets for the estimate and bounds were fixed
from explicit inversions before testing LiteCompute. No change to the
acceptance tolerance was made. See the [full values](../../tests/science/conditional.tsv).
