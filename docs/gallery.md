# Street cards: what the scores look like on the ground

[← back to README](../README.md) · [interactive map](https://angelali2004.github.io/seen-from-the-street/)

Eleven sampling points, chosen to illustrate the main findings, including one where the model gets it wrong.
Each card shows the four road-relative views (forward, right frontage, back, left frontage), the Mask2Former
segmentation, the point's E/S/G/ESG z-scores, and its seven indicators next to the study-area median.

Only these points are published. The full set of 7,938 images is not redistributed, per the Google Maps Platform Terms. Imagery © Google.

## Archer Avenue, Chinatown core

In the High–High cluster: people on the sidewalks and light traffic pressure, so S is far above average.

![Archer Avenue, Chinatown core](showcase/pt_00405.jpg)

## Wentworth Avenue, Chinatown

The commercial spine. People drive the Social score even though there's almost no greenery.

![Wentworth Avenue, Chinatown](showcase/pt_00477.jpg)

## West 22nd Place, Chinatown

Dense residential street lined with parked cars on both curbs. Vehicle pressure pulls S far below average.

![West 22nd Place, Chinatown](showcase/pt_00581.jpg)

## South LaSalle Street, southern Chinatown

Expressway edge: concrete barriers read as blank wall and there is no shade, so E falls to among the lowest in the study area.

![South LaSalle Street, southern Chinatown](showcase/pt_00254.jpg)

## West Cullerton Street, Pilsen

In the greenest block group: about 40% of the view is vegetation. The same block group has the lowest Social score.

![West Cullerton Street, Pilsen](showcase/pt_01571.jpg)

## West 18th Place, northwestern Pilsen

The lowest-scoring point in the Low–Low cluster: cars crowd the roadway, little sidewalk in view, no one walking.

![West 18th Place, northwestern Pilsen](showcase/pt_01476.jpg)

## South Hoyne Avenue, Pilsen

A High–Low outlier next to the Low–Low cluster: similar fabric, but more visible sidewalk and fewer cars in the street.

![South Hoyne Avenue, Pilsen](showcase/pt_01580.jpg)

## West 18th Street, Pilsen

Pilsen's main commercial street. Pedestrians and low traffic pressure give it one of the neighborhood's top Social scores.

![West 18th Street, Pilsen](showcase/pt_00826.jpg)

## South Blue Island Avenue, Pilsen

Pilsen's highest-ESG point: people, wide sidewalks, and street infrastructure together.

![South Blue Island Avenue, Pilsen](showcase/pt_01049.jpg)

## West 31st Street, industrial Pilsen

Ratios can reward emptiness: no vehicles and no people, yet S is above average. That is quiet, not social vitality.

![West 31st Street, industrial Pilsen](showcase/pt_01890.jpg)

## Cermak Road under the rail viaduct, Chinatown

What the model gets wrong: Cityscapes has no elevated rail, so the viaduct's underside is read as road, wall and signs. Validation on Chicago imagery comes next.

![Cermak Road under the rail viaduct, Chinatown](showcase/pt_00374.jpg)

---
Cards are built with `pipeline/04_visualize/make_showcase.py` (it needs the raw images and label PNGs, which are not in the repository).
