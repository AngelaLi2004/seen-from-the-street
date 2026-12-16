# Thesis proposal (May 2026)

📄 **[Li_2026_thesis_proposal.pdf](Li_2026_thesis_proposal.pdf)** (16 pages)

**A Neighborhood-Scale ESG Assessment of Urban Environments Using Street View Imagery:
A Case Study of Chicago Chinatown and Pilsen**
Meixian (Angela) Li · Advisor: **Dr. Yue Lin**, Assistant Professor, Department of Geography & Geographic
Information Science, University of Illinois Urbana-Champaign

The proposal sets out the problem (single-dimension street-view studies and the data-equity gap for minority
neighborhoods), the ESG-at-the-neighborhood-scale framework, the study area, the planned methods, and a timeline
running from May to December 2026.

## Research questions

1. How can an interpretable computer-vision pipeline be designed to map street-view visual cues to an ESG conceptual framework?
2. How can block-group E, S, and G scores and an integrated ESG profile be quantified from street-view imagery for Chicago minority neighborhoods?
3. What differences emerge between Chinatown and Pilsen, and how do these vary across block groups within each neighborhood?

## From proposal to thesis: what changed and why

Research doesn't always go to plan. These are the decisions made between the proposal and the final thesis,
each with its reason. All are documented in the thesis's Data and Methods section.

| Proposal | Final thesis | Why |
|---|---|---|
| PSPNet (ResNet, 2017) | **Mask2Former, Swin-L** (2022) | about 5 points higher Cityscapes mIoU; better on thin and small objects (poles, signs, people) that drive S and G; public weights, so no retraining |
| Images resized to 1024 × 512 | 640 × 640, inference at short side 1024 | native Static API size; Cityscapes test scale |
| Fixed compass headings | **Road-relative headings** (forward, right, back, left) | each of the four views means the same thing at every point |
| 9 indicators, incl. a "streetscape maintenance proxy" | **7 indicators**; maintenance → *street infrastructure* (poles, lights, signs) | maintenance isn't a Cityscapes class; two sidewalk indicators were near-duplicates of the walking space ratio |
| Kernel density smoothing before aggregation | **Mean of points** per block group (boundary points count for both sides) | a density surface of a ratio mixes the indicator value with sampling density |
| Exploratory factor analysis weights | **Equal weights**; factor weights as a robustness check | 2–3 indicators per dimension and 32 block groups make data-driven weights unstable (ρ = 0.95–0.96 between schemes) |
| Coefficient of variation for internal inequality | SD, IQR, range; **Local Moran's I** clusters | scores are z-scores centered near 0, so CV is unstable |
| POI diversity; murals and bilingual signage in S | Future work | not Cityscapes classes; they need OCR or detection |
| ACS correlations, manual validation of a 5% subset | Future work ([docs/data-equity.md](../docs/data-equity.md)) | tools are ready in `evaluation/` and `pipeline/02_segment/` |
