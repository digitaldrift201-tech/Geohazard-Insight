# GeoHazard Insight 🌍

**Earthquake, flood, drought and landslide hazard mapping, analysis
and alerts** — with a focus on Afghanistan and the Hindu Kush region,
where all four hazards meet.

د سېلابونو، وچکالۍ، ځمکښوېدنې او زلزلو د خطرونو نقشه، تحلیل او خبرتیا

**Live page:** https://digitaldrift201-tech.github.io/Geohazard-Insight/

## What it does

- 🗺️ **Live earthquake map** — the past 7 days of M2.5+ earthquakes
  worldwide, from the official USGS feed, sized and coloured by
  magnitude
- 🇦🇫 **Afghanistan region filter** — one tap to focus on the Hindu
  Kush, one of the most seismically active regions on Earth
- 📊 **At-a-glance stats** — total quakes, strong quakes, strongest
  magnitude, and activity near Afghanistan
- ⚠️ **Hazard guides** in English and Pashto: what to do before,
  during and after floods, drought, landslides and earthquakes

## Why

Afghanistan faces earthquakes in the Hindu Kush, flash floods in its
valleys, landslides on its mountain roads, and recurring drought —
often with little warning in local languages. GeoHazard Insight puts
open hazard data and practical guidance in one free page anyone can
open on a phone.

## Data sources

- Earthquakes: [USGS Earthquake Hazards Program](https://earthquake.usgs.gov/)
  GeoJSON feed (public domain)
- Map tiles: © OpenStreetMap contributors

## Roadmap

- Flood and rainfall layers from open weather data
- Drought indicators (rainfall anomaly, snowpack)
- Landslide susceptibility for mountain roads
- Pashto and Dari alert summaries
- Historical earthquake archive for Afghanistan

## License

MIT — free to use, copy and improve.

## Python toolkit (v0.1.0)

Open-source Python toolkit for satellite-based flood mapping and
geospatial disaster analysis. Afghanistan (Logar flood case study) is
the first test area; the code is written to work for any region.

First module: **flood detection** from Sentinel-1 before/after
imagery using backscatter change detection.

### Install

```bash
git clone https://github.com/digitaldrift201-tech/Geohazard-Insight
cd Geohazard-Insight
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
```

### Quickstart (synthetic sample data)

```bash
python examples/make_sample.py
geohazard info sample_data/before.tif
geohazard flood sample_data/before.tif sample_data/after.tif --out flood_mask.tif
pytest -q
```

`geohazard flood` writes a GeoTIFF mask (1 = likely flooded) that
opens in QGIS, and prints a report with flooded area, method and
limitations.

### Limitations — read before trusting a result

This is an approximation, not an exact diagnosis. Vegetation, urban
areas, smooth bare ground and permanent water can mislead Sentinel-1
backscatter. Always record the data source, dates, CRS and method,
and validate against reference or field data where possible.

### Roadmap

- v0.1: flood detection (this release), raster info, CLI, tests
- v0.2: Sentinel-1 search via STAC, GeoJSON export, analysis reports,
  test areas in other countries
- Later: drought and landslide modules, API (FastAPI), web map,
  possible QGIS plugin

Contributions welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and
the starter ideas in [docs/first-issues.md](docs/first-issues.md).
