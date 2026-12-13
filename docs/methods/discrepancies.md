# Procedures on hold

The following comparisons failed the predeclared rule of 1e-12 absolute
plus 1e-10 relative error on macOS arm64. The reference is R 4.6.2
on Linux arm64. See [reference.tsv](../../tests/science/reference.tsv)
and [the independent R script](../../tests/science/oracle.R).

| Quantity | R | SciPy 1.18.0 |
| --- | ---: | ---: |
| Tukey B minus A, lower simultaneous endpoint | 0.042650050304030351 | 0.042650022993711456 |
| Games–Howell C minus A, adjusted probability | 0.000041853078307618752 | 0.00004185327387695725 |

Run the bundled Python interpreter on `tests/science/posthoc.py` to
reproduce all discrepancies. The diagnostic exits unsuccessfully while
they remain. The API independently checks that these methods are withheld.
Keep these outcomes separate. Review studentized range quadrature and quantile
inversion with an independent numerical specialist before considering changes.
Do not infer which implementation is correct from the difference alone.
