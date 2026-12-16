# The thesis

**A Neighborhood-Scale ESG Assessment of Urban Environments Using Street View Imagery:
A Case Study of Chicago Chinatown and Pilsen**
Meixian (Angela) Li · Undergraduate thesis · Department of Geography & Geographic Information Science,
University of Illinois Urbana-Champaign, 2026 · Advisor: Dr. Yue Lin

> The final PDF will be added here. The proposal is in [../proposal/](../proposal/).

## Abstract

Minority neighborhoods are often represented in urban data through broad demographic and administrative
indicators, while the everyday conditions of their streets remain weakly measured. This thesis develops a
replicable and interpretable computer-vision framework that adapts the Environmental, Social, and Governance
(ESG) concept to the neighborhood scale and applies it to two of Chicago's long-standing minority
neighborhoods, Chinatown (Armour Square) and Pilsen (Lower West Side). Google Street View imagery was
collected at 50-meter intervals along the street network of 32 census block groups (2,029 usable sampling
points; four road-relative headings each) and segmented with a Cityscapes-pretrained Mask2Former model.
Seven pixel-proportion indicators (green view rate, sky view rate, visual enclosure, traffic interference,
pedestrian presence, walking space ratio, and street infrastructure) were standardized, combined with equal
weights into E, S, and G scores, and integrated into a composite ESG index for every block group.

Integrated ESG scores are significantly spatially clustered (Global Moran's I = 0.306, z = 2.64, p = 0.008).
Local Moran's I identifies a High-High cluster in northern Chinatown and a Low-Low cluster in northwestern
Pilsen, with two High-Low outliers on the edge of the Pilsen cluster. The dimensions do not move together:
Environmental scores are highest in Pilsen's northern residential grid, whereas Social and Governance scores
are highest in northern Chinatown and along the industrial river corridor. Between the two neighborhoods,
Chinatown scores markedly higher on the Social dimension (standardized mean difference d = 1.57) and higher
on the integrated index (d = 0.96), whereas Pilsen scores higher on the Environmental dimension (d = −0.50);
both neighborhoods contain sharp internal contrasts that follow documented infrastructure, land-use, and
governance legacies. The framework shows that street-level imagery can make within-neighborhood differences
legible at the scale where planning decisions are made, while every score remains traceable to named,
visible features of the streetscape.

**Keywords:** ESG, street view imagery, semantic segmentation, data equity
