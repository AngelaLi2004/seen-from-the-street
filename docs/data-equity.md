# Data equity, and the tool's own blind spots

[← back to README](../README.md)

## The motivation

Data are not neutral. What gets counted, and whose experience becomes legible to planners, reflects
institutional priorities ([D'Ignazio & Klein, 2020](https://mitpress.mit.edu/9780262044004/data-feminism/); [Taylor, 2017](https://doi.org/10.1177/2053951717736335)). Historically marginalized
communities are underrepresented in conventional urban data ([Heeks & Shekhar, 2019](https://doi.org/10.1080/1369118X.2019.1599039)). In AI-assisted
planning, that gap can become a feedback loop: less data, less attention, fewer resources
([Jagadish et al., 2022](https://doi.org/10.1145/3533425)).

Census data describe population, income, and housing, but not sidewalks, shade, or street life.
Remote sensing measures canopy from above, but not what a pedestrian sees. Street View imagery
gives ground-level evidence of the visible built environment, which can partly correct for both.

## The caution

Data equity applies to **the tool as well as the problem**. The coverage gaps below are part of
the result, not footnotes.

| Blind spot | What it means here |
|---|---|
| **The camera follows cars** | Sampling uses OSM's drivable network. Pilsen's rear alleys, plazas, and park interiors are missing, even though much daily life happens there. |
| **Imagery ages unevenly** | Capture dates run July 2007 – Sept 2026. 79% are 2024–2026, but older images cluster in industrial areas. Season affects vegetation. |
| **Some places have no usable image** | Of 2,112 candidate points, 60 were user photos or too old, 12 were misaligned panoramas, and 11 had no coverage. 2,029 (96.1%) were kept. |
| **Pixel shares aren't physical measurements** | A wide street shows more road and sky than a narrow one, whatever the real sidewalk width or canopy. |
| **Ratios can reward emptiness** | A deserted industrial street has low vehicle pressure and so a high S score. That is low traffic, not social vitality. |
| **Snapshots of people are noisy** | Pedestrian counts depend on the time of day and the day of the drive-by. |
| **European training data** | Mask2Former was trained on Cityscapes (50 European cities). Chicago's wider streets, elevated rail, and lines of parked cars weren't in it. It has not yet been validated on Chicago images. |
| **Small n, modifiable units** | 32 block groups of very different sizes, so MAUP applies and Moran's I has limited power. |
| **Two neighborhoods** | Results are descriptive and not causal, and they don't generalize on their own. |

<p align="center"><img src="figures/imagery_age.png" width="75%" alt="Panorama capture year"></p>

## Next steps

1. **Validate segmentation on Chicago:** hand-label about 20 images stratified by neighborhood
   and street type, and report per-class IoU for sidewalk, pole, and person.
   Tools: `pipeline/02_segment/select_validation_images.py`, `evaluate_validation.py`, and
   [`evaluation/`](../evaluation/).
2. **Link to social context:** Spearman correlations between block-group scores and ACS 2019–2023
   (income, poverty, race and ethnicity, tenure). GEOIDs already match the ACS block groups.
3. **Sensitivity of the value judgments:** reverse the sign of sky view rate and check whether
   the LISA clusters hold. Test other spatial-weight definitions.
4. **Cultural indicators:** bilingual signage and murals are central to these neighborhoods but
   aren't Cityscapes classes. OCR and detection could add them.
5. **Ground truth from residents:** surveys or participatory mapping with community organizations.
6. **Time:** historical Street View imagery to track redevelopment pressure in Pilsen.
