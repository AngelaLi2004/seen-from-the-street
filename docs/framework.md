# The framework: ESG, rebuilt at street level

[← back to README](../README.md)

## Why ESG, and why the neighborhood?

ESG started in corporate finance as a way to rate a firm's non-financial risks. Urban researchers
have borrowed its three pillars for whole cities (Guo & He, 2024; Shao & Min, 2025). But city-wide
averages hide inequality *inside* cities (Hsu et al., 2020), and composite indices can bury their
own components (OECD/JRC, 2008). This project moves ESG down to the **census block group**: small
enough to show differences between blocks, large enough to carry meaningful indicators and to
connect to ACS socioeconomic data.

At that scale each pillar takes on a concrete, visible meaning:

| Pillar | Working definition | You can see it as… |
|---|---|---|
| **Environmental** | Ecological quality, thermal comfort, physical openness | street-tree canopy; viaduct shadows; exposed sky over wide corridors |
| **Social** | Pedestrian experience and visible social life of the street (Klinenberg's *social infrastructure*) | people on sidewalks; parked and moving cars dominating residential blocks |
| **Governance** | Fair allocation and public provision of street space (road space as spatial justice, Nello-Deakin 2019) | how much of the view is sidewalk; poles, street lights, and signs as visible public investment |

## Indicators

Pixel counts come from Mask2Former (Swin-L, Cityscapes, 19 classes). For each sampling point the
four headings are **pooled before ratios are taken**, so one sideways image with almost no road
can't blow up a ratio like vehicles ÷ road.

| Dim. | Indicator | Formula | Dir. | Rationale |
|---|---|---|---|---|
| E | Green view rate | vegetation / all | + | eye-level greenery (Li et al., 2015) |
| E | Sky view rate | sky / all | − | open sky as a proxy for lack of shade and heat exposure (Middel et al., 2019) |
| E | Visual enclosure | wall / building | − | blank walls relative to building frontage. Undefined (set to 0) when buildings are < 0.5% of the view |
| S | Traffic interference | (car + truck + bus + train + motorcycle) / road | − | vehicle pressure on the pedestrian experience |
| S | Pedestrian presence | person / all | + | visible street activity |
| G | Walking space ratio | sidewalk / all | + | space given to pedestrians |
| G | Street infrastructure | (pole + traffic light + traffic sign) / all | + | visible public investment |

**Normative choices, stated openly**

- *Sky is negative.* In a city with hot summers, open sky means less shade. Many aesthetic studies
  treat openness as positive. This is the main value judgment in E, and reversing it is a planned
  sensitivity test.
- *"Maintenance" was dropped.* It isn't a Cityscapes class and couldn't be measured reliably.
  Street infrastructure replaced it.
- *One sidewalk indicator, not three.* The proposal's walkway ratio and relative walking width were
  near-duplicates of the walking space ratio. Keeping all three would have counted sidewalks three times in G.

## From indicators to scores (OECD/JRC handbook)

1. **Winsorize** each indicator at the 1st and 99th percentiles, for example to tame a point under
   a viaduct with almost no sky.
2. **z-score** across all 2,029 points of *both* neighborhoods, so Chinatown and Pilsen share one
   scale. **Flip** negative indicators so that higher always means better.
3. **E, S, G** = equal-weight mean of their oriented z-scores, re-standardized.
4. **ESG** = z((E + S + G) / 3).
5. **Block group** = mean of its points. Block-group boundaries usually run down street centerlines,
   so a point on a boundary street describes frontage on *both* sides and counts for both.
   Block groups hold 39–331 points (median 64.5).

**Why equal weights?** With two or three indicators per dimension and 32 block groups, data-driven
weights are unstable and hard to explain. Equal weights keep each score readable as "an average of
named visual features." Factor-analysis weights (PCA + varimax, squared rotated loadings scaled by
explained variance) serve as the **robustness check**: Spearman ρ = 0.95 (E) and 0.96 (ESG)
between the two schemes, and the top and bottom five block groups don't change. S and G are
identical under both schemes, because with two indicators both load equally. KMO = 0.55 and
Bartlett's test is significant: factor extraction is possible, but sampling adequacy is modest.
That is one more reason to keep equal weights.

## Spatial statistics

Global and Local Moran's I on block-group ESG, with inverse-distance weights between centroids,
an 803.6 m distance band (every block group has at least one neighbor), row standardization,
499 permutations, and no FDR correction (ArcGIS Pro defaults). `pipeline/03_score/spatial_stats.py`
reimplements this in numpy: I = 0.306, E[I] = −0.032, z = 2.64, p = 0.008.
The local clusters come from random permutations, so block groups near p = 0.05 can change
category between runs or software.

## Why Mask2Former?

| Model | Year | Backbone | Cityscapes val mIoU (single scale) |
|---|---|---|---|
| FCN | 2015 | ResNet-101-D8 | 75.45 |
| PSPNet | 2017 | ResNet-101-D8 | 78.34 |
| SegFormer | 2021 | MiT-B5 | 82.25 |
| **Mask2Former** | 2022 | Swin-L (IN-21K) | **83.30** |

Published model-zoo numbers, not measured on Chicago images and not a controlled comparison.
Mask2Former was also chosen because its mask-classification design handles thin and small objects
(poles, signs, people), which drive the S and G indicators. It was run at Cityscapes test scale
(short side 1024, fp16) through Hugging Face Transformers on a Colab GPU. The pipeline is
**model-agnostic**: any Cityscapes-compatible segmenter that writes per-class pixel counts can
replace it.
