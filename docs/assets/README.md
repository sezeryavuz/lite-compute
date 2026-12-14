# Artwork and captures

LiteCompute contributors drew the six SVGs in this directory for this project.
The four hero sources share the measurements in [Motion](../../web/examples/motion.csv)
and the checked core result in [the test vectors](../../testdata/vectors.json).
The wide versions use a 1600 by 420 view box. A taller alternative preserves the
table and receipt on a phone. The other two diagrams describe the coordinator
and sharing boundary. Every SVG is editable source. There are no external
references, borrowed icons, embedded scripts or remote fonts.

The PNG files are unedited viewport or full-page captures of the embedded
interface. Factorial uses `4ac8f15` with the interval for x expanded. Assay
uses `88ceb69`. The selection preview uses `96218f9`.
The line comparison and both replays use `39d0de8`. Sharing uses `edd4a21`.
A temporary Chromium profile ran
[the browser contract](../../tests/contract/browser.py) on macOS arm64 with
the small profile and the CC0 Motion, Assay and Factorial demonstrations.
Short study and run IDs come from these disposable libraries. Their bytes
change on each capture. Input digests and analytical results must still agree.

* [Exclusions](exclusions.png) shows seven records, the inclusive time
  selection, one missing distance and five complete pairs. The same screen
  gives the worker's deadline, memory allowance and scratch space.
* [Correction](correction.png) compares immutable versions of Motion and
  identifies the change in the fifth distance. The slider at 4 s shows
  both fitted distances and the increase of 0.6 m. The point inspector
  shows 9 m observed, 8.6 m fitted and a positive residual of 0.4 m.
* [Assay](assay.png) displays the Welch interval, the range and skewness
  of each group, the control and missing observations it excludes.
* [Factorial](factorial.png) shows all three coefficients and their marginal
  intervals. The detail view spans the two limits for x and lists the
  estimate, lower and upper limits and standard error in millivolts.
* [Export](export.png) shows the actual files in a reviewed full package.
* [Replay](replay.png) and [narrow replay](narrow.png) show the same
  independently imported correction in light and dark layouts.

Use [the test environment](../maintenance/implementation.md), then run
the following commands in a clean disposable checkout.

```sh
python3 -B tests/science/independent.py
python3 -B tests/contract/motion.py "$exe"
LC_CAPTURES="$PWD/build/captures" python3 -B tests/contract/browser.py "$exe"
python3 -B tests/maintenance/artwork.py
```

Review each capture at 320 px and desktop widths. Inspect long labels,
keyboard focus, scrolling, dark mode, empty, loading and denied views.
Check the page without images. Compare every success claim with the actual
replay in a second library. Review the generated files for sample-only
content and absent user paths, cookies, login information, real records
and auxiliary metadata. Retain only the approved seven PNGs. The browser
script renders each full layout as a single viewport and checks
that it contains the footer. The repository test rejects unrecognized PNG
chunks, oversized files, blank headers and repeated header pixels.

The SVGs request local system UI, monospace and Georgia or a generic serif.
The interface uses the same families. Viewers supply their own installed
fonts under the terms of their system. No font programs or glyph outlines
are redistributed. Original artwork, interface captures and descriptions
are **CC-BY-4.0**. Credit LiteCompute contributors, link to
[these sources](https://github.com/sezeryavuz/lite-compute) and the
[license](https://creativecommons.org/licenses/by/4.0/), and describe changes.
Software and dedicated fixtures have [separate terms](../../NOTICE).
