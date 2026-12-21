# First GitHub issues to open (drafts)

Copy each into a GitHub issue when ready. Label the small ones
`good first issue` so new contributors can find them.

1. **Add permanent-water mask** — exclude pixels that are water in the
   "before" image from the flood mask. Acceptance: new option in
   `detect_flood`, test with synthetic data. (`good first issue`)
2. **Export flood extent as GeoJSON** — vectorize the mask so it opens
   in QGIS/Google Earth. Acceptance: `geohazard flood --geojson out.geojson`.
3. **Sentinel-1 search via STAC** — find before/after scenes for a
   given area and dates using PySTAC. Acceptance: prints scene IDs and
   dates for a Logar test area.
4. **Analysis report file** — write a JSON/Markdown report with data
   source, dates, CRS, method, threshold and limitations next to
   every output. (`good first issue`)
5. **Validate on a reference dataset** — run the detector on a
   STURM-Flood sample and report false positives/negatives.
6. **Pashto README section** — translate install + quickstart.
   (`good first issue`)
