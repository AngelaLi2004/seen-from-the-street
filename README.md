<p align="center">
  <img src="docs/figures/hero_points.png" alt="2,029 Street View sampling points across Chicago's Chinatown and Pilsen, each colored by its ESG score" width="100%">
</p>

<h1 align="center">Seen from the Street</h1>

<p align="center">
  <b>A neighborhood-scale ESG audit of Chicago's Chinatown and Pilsen, built from Street View imagery and computer vision</b><br>
  <i>Geographic equity · interpretable computer vision · policy you can trace back to the curb</i>
</p>

<p align="center">
  Meixian (Angela) Li · Undergraduate thesis, Department of Geography &amp; Geographic Information Science,
  University of Illinois Urbana-Champaign, 2026<br>
  <b>Faculty advisor: Dr. Yue Lin</b>, Assistant Professor, Department of Geography &amp; Geographic Information Science
</p>

<p align="center">
  <a href="https://angelali2004.github.io/seen-from-the-street/"><b>🗺 Explore the interactive map</b></a> ·
  <a href="#key-findings">Findings</a> ·
  <a href="docs/gallery.md">Street cards</a> ·
  <a href="docs/policy.md">Policy lens</a> ·
  <a href="docs/framework.md">Method</a> ·
  <a href="proposal/">Proposal</a> ·
  <a href="#key-readings-and-policy-sources">Readings</a> ·
  <a href="#reproduce-in-one-minute">Reproduce</a>
</p>

---

> Census tables say **who lives** in a neighborhood.
> They do not say whether its sidewalks are wide, its streets are shaded, or anyone is walking on them.
> For minority neighborhoods, the everyday street is often the part that official data never sees.

This repository is the open-source companion to my undergraduate thesis in Geography & GIS at the
University of Illinois Urbana-Champaign, advised by Dr. Yue Lin. It turns **7,938 Google Street View images** into
**Environmental, Social, and Governance (ESG) scores** for every census block group in two of
Chicago's long-standing minority neighborhoods: **Chinatown (Armour Square)** and **Pilsen (Lower West Side)**.

The guiding idea is **data equity**. Instead of a black-box "street quality" score, every number
here comes from **named, visible things**: trees, open sky, blank walls, parked cars, people,
sidewalks, and street lights. Planners and residents can check it, explain it, and challenge it.

## The pipeline at a glance

```mermaid
flowchart LR
    A["🛣️ OSM street network<br/>every 50 m · 32 block groups"] --> B["📷 Street View<br/>4 road-relative headings<br/>2,029 points · 7,938 images"]
    B --> C["🧠 Mask2Former Swin-L<br/>Cityscapes, 19 classes<br/>pixel-level labels"]
    C --> D["📐 7 pixel-share indicators<br/>green · sky · blank wall<br/>vehicles · people<br/>sidewalk · street furniture"]
    D --> E["⚖️ E · S · G → ESG<br/>winsorize → z → equal weights<br/>(OECD/JRC handbook)"]
    E --> F["🗺️ Block-group maps<br/>Moran's I · LISA<br/>policy reading"]
```

| Dimension | What it means at street level | Indicators (pixel share of the view) |
|---|---|---|
| **E**nvironmental | Greenery, shade, and how open the street feels | green view ↑, open sky ↓ (heat exposure), blank-wall enclosure ↓ |
| **S**ocial | Whether the street is a place for people | pedestrian presence ↑, vehicle pressure on the roadway ↓ |
| **G**overnance | How public space and investment are distributed | sidewalk share ↑, poles, lights and signs ↑ |

↑ = more is better, ↓ = more is worse. Full definitions and rationale: [docs/framework.md](docs/framework.md).

## Key findings

<p align="center"><img src="docs/figures/esg_maps.png" alt="Block-group maps of E, S, G and integrated ESG" width="100%"></p>

**1. The three dimensions follow different maps.**
Pilsen's tree-lined northern grid has the best Environmental conditions in the study area.
Chinatown's commercial core leads on Social and Governance. A greenery-only or walkability-only
index would rank these places very differently.

<table><tr>
<td width="50%"><img src="docs/figures/e_vs_s_tradeoff.png" alt="E versus S scatter"></td>
<td width="50%">

**2. Green streets aren't automatically livable streets.**
The **greenest** block group in the study area (Pilsen, `170318412003`, E = 0.52) has the
**lowest** Social score (S = −0.83). Its streets are tree-lined, but parked cars fill the roadway.
Across all 32 block groups, E is negatively rank-correlated with S (ρ = −0.28) and with G (ρ = −0.43).

</td></tr></table>

**3. Advantage and disadvantage cluster in space.**
Integrated ESG is significantly clustered (**Global Moran's I = 0.306, z = 2.64, p = 0.008**).
A **High–High** cluster sits on northern Chinatown, almost exactly on the footprint of its self-taxing
Special Service Area #73. A **Low–Low** cluster sits in northwestern Pilsen, where curbside
parking, little street furniture, and few pedestrians coincide.

<table><tr>
<td width="50%"><img src="docs/figures/lisa_clusters.png" alt="LISA cluster map"></td>
<td width="50%"><img src="docs/figures/neighborhood_comparison.png" alt="Neighborhood comparison"></td>
</tr></table>

**4. Two neighborhoods, two kinds of inequality.**

| Block-group mean (SD) | Chinatown (n = 8) | Pilsen (n = 24) | Cohen's d | Mann–Whitney p |
|---|---|---|---|---|
| Environmental | 0.03 (0.23) | 0.17 (0.29) | −0.50 | 0.135 |
| Social | **0.27 (0.26)** | −0.14 (0.26) | **1.57** | **< 0.001** |
| Governance | 0.08 (0.28) | −0.08 (0.23) | 0.64 | 0.147 |
| Integrated ESG | 0.22 (0.31) | −0.03 (0.24) | 0.96 | 0.086 |

Chinatown splits **north vs. south**: the commercial core scores high, while blocks hemmed in by
expressways and rail viaducts score low. Its Environmental deficit comes from blank walls rather
than missing trees: green view is about the same in both neighborhoods (17.2% vs. 16.5%).
Pilsen splits **east vs. west**: the western block groups average −0.17 on ESG, the eastern ones +0.09.

**5. The result holds when the weights change.** Switching from equal weights to factor-analysis
weights barely moves the rankings (Spearman ρ = 0.95–0.96 for E and ESG). The top five and
bottom five block groups stay the same.

## Street-level evidence

Every score can be checked against the imagery behind it. Three of the eleven [street cards](docs/gallery.md):

<p align="center"><img src="docs/showcase/pt_01571.jpg" alt="West Cullerton Street, Pilsen: tree-lined but car-filled" width="100%"></p>
<p align="center"><img src="docs/showcase/pt_00581.jpg" alt="West 22nd Place, Chinatown: parked cars on both curbs" width="100%"></p>
<p align="center"><img src="docs/showcase/pt_01890.jpg" alt="West 31st Street, industrial Pilsen: empty streets score well on S" width="100%"></p>

**[→ All 11 street cards](docs/gallery.md)**, including the Chinatown core, the Low–Low cluster and its
High–Low neighbor, the expressway edge, and one point where the model gets it wrong.

## From pixels to policy

Every score can be traced back to an intervention. Full discussion: [docs/policy.md](docs/policy.md).

| What the streets show | Where | Policy hook |
|---|---|---|
| Lowest E: open sky, blank viaduct and expressway walls, little canopy | Southern Chinatown; Pilsen's canal-side industrial corridor | **Our Roots Chicago** (75,000 trees by 2027) names Armour Square a priority area. The Lower West Side has environmental-justice tracts and the most room to plant, but may not be on the initial list. |
| Low S and G: parked cars crowd the view, little street furniture | Northwestern Pilsen (Low–Low cluster) | 2025's parking-minimum repeal doesn't reach **curbside** parking. Corner daylighting and a review of residential permit parking would. |
| High S and G around a self-taxing streetscape district | Northern Chinatown (High–High cluster) | **SSA #73** shows what sustained, locally governed maintenance looks like on camera. |
| An industrial edge waiting to be greened | Pilsen, former BNSF line | **El Paseo trail**: green it *"just green enough"*, and tie it to the 20% affordable-housing pilot so it doesn't become another 606. |
| Differences *within* census tracts | Chinatown core vs. south edge; east vs. west Pilsen | Chicago's Environmental Justice Index targets tracts. Block-group street evidence shows what tract averages hide. |

## Explore

**[→ Interactive map](https://angelali2004.github.io/seen-from-the-street/)**: switch between
E / S / G / ESG, view all 2,029 street points, see the LISA clusters, and click any block group
to see which visible features push its score up or down.

## Reproduce in one minute

The derived data (per-image pixel counts from Mask2Former) are in this repository, so you can
rebuild every score, statistic, figure, and the web map **without a Google API key or a GPU**:

```bash
git clone https://github.com/AngelaLi2004/seen-from-the-street.git
cd seen-from-the-street
pip install -r requirements.txt
python pipeline/03_score/esg_scores.py --check   # scores + robustness, compared with the thesis
python pipeline/03_score/spatial_stats.py        # Global & Local Moran's I
python pipeline/04_visualize/make_figures.py     # docs/figures/*.png
python pipeline/04_visualize/make_web_map.py     # docs/index.html
```

`--check` compares the rebuilt block-group results with the published thesis values:
all seven indicators match exactly, E/S/G/ESG match within 0.002, and all 32 ESG ranks are identical.

To run the **whole pipeline** on a new city (collection → segmentation → scores), see
[docs/reproduce.md](docs/reproduce.md).

## Repository map

```
seen-from-the-street/
├── pipeline/
│   ├── 01_collect/      OSM sampling, Street View metadata QC + download (road-relative headings)
│   ├── 02_segment/      Mask2Former inference, pixel stats, manual-validation tools
│   ├── 03_score/        esg_scores.py (indicators → E/S/G/ESG), spatial_stats.py (Moran, LISA)
│   └── 04_visualize/    figures + interactive web map
├── evaluation/          model-agnostic benchmark: score any segmenter against hand labels
├── notebooks/           Colab notebook used for GPU inference
├── data/
│   ├── segmentation/    pixel_stats.csv: 7,938 images × 19 Cityscapes classes (+ metadata)
│   └── results/         bg_scores_thesis.geojson: the 32 block-group results in the thesis
├── docs/                framework, policy lens, data equity, street cards, references, figures, web map
├── proposal/            thesis proposal (PDF) + what changed from proposal to thesis
└── paper/               thesis abstract & citation
```

## Data equity cuts both ways

The tool has blind spots too, and they are part of the result:

- **The camera only goes where cars go.** Pilsen's rear alleys, where children play and
  neighbors meet, are outside the drivable network and missing from the imagery.
- **Imagery ages unevenly.** Capture dates run from 2007 to 2026. 79% are from 2024–2026,
  and the older images cluster in industrial areas.
- **Emptiness can look like a good score.** A deserted industrial street has low "vehicle pressure."
  Ratios need to be read alongside the imagery and land use.
- **The model learned on European streets.** Mask2Former was trained on Cityscapes. Validating it
  on Chicago imagery is the next step ([evaluation/](evaluation/) is ready for it).

<p align="center"><img src="docs/figures/imagery_age.png" alt="Capture year of Street View panoramas" width="70%"></p>

More in [docs/data-equity.md](docs/data-equity.md).

## Key readings and policy sources

The work this project builds on. Full list: [docs/references.md](docs/references.md).

**The framework it adapts**
- Xie, Liu & Wang (2025). [Developing a replicable ESG-based framework for assessing community perception using street view imagery and POI data](https://doi.org/10.3390/ijgi14090338). *ISPRS IJGI* 14(9). The street-view ESG pipeline this thesis brings to a U.S. context.
- OECD/JRC (2008). [Handbook on Constructing Composite Indicators](https://doi.org/10.1787/9789264043466-en). Winsorizing, standardization, weighting, robustness.

**Street view imagery and computer vision**
- Biljecki & Ito (2021). [Street view imagery in urban analytics and GIS: A review](https://doi.org/10.1016/j.landurbplan.2021.104217). *Landscape and Urban Planning*.
- Cheng et al. (2022). [Masked-attention mask transformer for universal image segmentation (Mask2Former)](https://doi.org/10.1109/CVPR52688.2022.00135). *CVPR*.
- Cordts et al. (2016). [The Cityscapes dataset](https://doi.org/10.1109/CVPR.2016.350). *CVPR*. The 19 classes behind every indicator.
- Li et al. (2015). [Assessing street-level urban greenery using Google Street View and a modified Green View Index](https://doi.org/10.1016/j.ufug.2015.06.006).
- Middel et al. (2019). [Urban form and composition of street canyons](https://doi.org/10.1016/j.landurbplan.2018.12.001). Why open sky is read as heat exposure.
- Liu & Sevtsuk (2024). [Clarity or confusion: A review of computer vision street attributes](https://doi.org/10.1016/j.cities.2024.105022). The case for interpretable, validated indicators.
- Fan, Feng & Biljecki (2024). [Coverage and bias of street view imagery](https://doi.org/10.48550/arXiv.2409.15386). The tool's own blind spots.

**Data equity**
- D'Ignazio & Klein (2020). [*Data Feminism*](https://mitpress.mit.edu/9780262044004/data-feminism/). MIT Press.
- Heeks & Shekhar (2019). [Datafication, development and marginalised urban communities](https://doi.org/10.1080/1369118X.2019.1599039).
- Jagadish, Stoyanovich & Howe (2022). [The many facets of data equity](https://doi.org/10.1145/3533425).

**Neighborhoods, streets, and justice**
- Nello-Deakin (2019). [Is there such a thing as a 'fair' distribution of road space?](https://doi.org/10.1080/13574809.2019.1592664) Road space as spatial justice, the basis of the G pillar.
- Klinenberg (2018). *Palaces for the People*. Social infrastructure, the basis of the S pillar.
- Curran (2018). ['Mexicans love red' and other gentrification myths](https://doi.org/10.1177/0042098017736503). Pilsen.
- Jia (2021). [Chicago's Chinatown: Boundary maintenance and the built environment](https://doi.org/10.6082/uchicago.5490).
- Wolch, Byrne & Newell (2014). [Urban green space, public health, and environmental justice: "just green enough"](https://doi.org/10.1016/j.landurbplan.2014.01.017); Rigolon & Németh (2018), [green gentrification](https://doi.org/10.1016/j.cities.2018.03.016).

**Spatial statistics**
- Moran (1950), [doi:10.1093/biomet/37.1-2.17](https://doi.org/10.1093/biomet/37.1-2.17); Anselin (1995), [Local indicators of spatial association (LISA)](https://doi.org/10.1111/j.1538-4632.1995.tb00338.x); Boeing (2017), [OSMnx](https://doi.org/10.1016/j.compenvurbsys.2017.05.004).

**Plans and policies** (discussed in [docs/policy.md](docs/policy.md))
- [Chicago Urban Forest Management Plan (2023)](https://www.chicago.gov/content/dam/city/depts/streets/general/Chicago%20UF%20Management%20Plan_FINAL_January%202023.pdf) and [Our Roots Chicago (2022)](https://www.chicago.gov/city/en/depts/mayor/press_room/press_releases/2022/april/TreeEquityInitiative.html): 75,000 trees, priority areas
- [Chinatown Community Vision Plan (CMAP & CBCAC, 2015)](https://cmap.illinois.gov/wp-content/uploads/Chinatown-Community-Vision-Plan-Low-Resolution.pdf)
- [Chinatown Special Service Area #73](https://chinatownssa73.org/frequently-asked-questions/)
- [Chicago Environmental Justice Index methodology (CDPH, 2023)](https://www.chicago.gov/content/dam/city/depts/cdph/environment/CumulativeImpact/2023-nov/CIA_ChicagoEnvironmentalJusticeIndexMethodology_Updated_11.21.2023.pdf)
- [Pilsen–Little Village preservation strategy (2018)](https://www.chicago.gov/city/en/depts/mayor/press_room/press_releases/2018/november/PilsenLittleVillagePreservation.html) and the [affordable housing pilot area ordinance, MCC § 2-44-105](https://codelibrary.amlegal.com/codes/chicago/latest/chicago_il/0-0-0-2599189)
- El Paseo trail: [2016 announcement](https://www.chicago.gov/city/en/depts/mayor/press_room/press_releases/2016/march/Mayor_Emanuel_Announces_Paseo.html), [2024 return to design](https://news.wttw.com/2024/11/21/plan-transform-abandoned-railway-pilsen-sparks-gentrification-concerns-some-residents)
- [Parking minimums eliminated near transit (2025)](https://www.taftlaw.com/news-events/law-bulletins/chicago-eliminates-parking-requirements-for-transit-served-locations/)
- [Deal to shut Chicago's two coal-fired plants, incl. Fisk (2012)](https://dailyherald.com/article/20120301/business/703019933) · [Lower West Side urban forestry summary (CRTI, 2022)](https://chicagorti.org/app/uploads/2022/09/LowerWestSideSummary.pdf) · [2022 ward map](https://news.wttw.com/2022/05/16/chicago-city-council-votes-43-7-approve-new-ward-map-after-racially-polarizing-debate)

## Citation

```bibtex
@thesis{li2026seen,
  author  = {Li, Meixian (Angela)},
  title   = {A Neighborhood-Scale ESG Assessment of Urban Environments Using Street View Imagery:
             A Case Study of Chicago Chinatown and Pilsen},
  school  = {University of Illinois Urbana-Champaign, Department of Geography \& Geographic Information Science},
  type    = {Undergraduate thesis},
  year    = {2026}
}
```

## Acknowledgments

I am deeply grateful to my faculty advisor, **Dr. Yue Lin** (Department of Geography & Geographic Information
Science, University of Illinois Urbana-Champaign), for guidance throughout this project, from the proposal to the final thesis.

The method adapts the street-view ESG framework of Xie, Liu & Wang (2025,
*ISPRS IJGI* 14(9):338) to a U.S. context, replaces PSPNet with Mask2Former, and reframes the
design around data equity.

## License

Code: [MIT](LICENSE). Derived data and figures: [CC BY 4.0](data/LICENSE).
The full set of Street View images is **not** redistributed here, per the Google Maps Platform Terms.
Only the 11 illustrative [street cards](docs/gallery.md) are shown, with attribution (Imagery © Google).
The pipeline re-downloads all images with your own API key. Pano IDs, capture dates, and pixel counts are included.

