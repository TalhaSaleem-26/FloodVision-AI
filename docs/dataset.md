# Dataset and geographical splits

The project uses the hand-labeled subset of Sen1Floods11 v1.1. Input GeoTIFFs contain Sentinel-1 VV then VH polarization. The training loader expects paired 512 × 512 scenes and labels. Labels use `1` for water, `0` for non-water and `-1` for invalid pixels. A pixel with nodata or a nonfinite value in either SAR band is invalid even if its target label is otherwise usable. [Dataset configuration](../ml/configs/dataset.yaml) · [Dataset implementation](../ml/src/floodvision/datasets/flood_dataset.py)

| Partition | Tiles | Regions |
| --- | ---: | --- |
| Training | 340 | USA, India, Paraguay, Ghana, Sri Lanka, Somalia, Bolivia |
| Validation | 48 | Mekong, Nigeria |
| Independent test | 58 | Pakistan, Spain |

Keep event regions disjoint, fit preprocessing and compute class weights on the training partition, and select checkpoints from validation. Repeatedly using test scores to tune a new model would make the test partition unsuitable for estimating that model's independent performance. The training distribution records 8.56% water among labeled water and non-water pixels, compared with 23.92% in validation. This difference matters when interpreting accuracy and evaluating class weighting. [Split policy](../ml/configs/split.yaml) · [Geographical split files](../ml/data/splits/geographical/) · [Class distribution](../research/experiment-results/split_class_distribution.csv) · [Test regions](../research/experiment-results/test_regional_class_distribution.csv)

## Acquire and prepare the data

Obtain the v1.1 `HandLabeled` imagery and labels through the project maintainers' documented acquisition process. Place matched files under `ml/data/raw/Sen1Floods11/S1Hand/` and `ml/data/raw/Sen1Floods11/LabelHand/`. The loader matches `<sample_id>_S1Hand.tif` with `<sample_id>_LabelHand.tif` using the checked-in split CSVs. The official and geographical split directories serve different evaluations. Use the geographical files for this project's reported comparisons. Verify expected counts, image shapes, labels and sample IDs before training. [Upstream dataset guide](https://github.com/cloudtostreet/Sen1Floods11/blob/master/README.md) · [Bucket layout](https://github.com/cloudtostreet/Sen1Floods11/blob/master/docs/README.md) · [Acquisition script](../ml/scripts/download_data.py)

## Attribution and licensing

The upstream project attributes Sen1Floods11 to Cloud to Street and requests citation of Bonafilia, Tellman, Anderson and Issenberg, *Sen1Floods11: A Georeferenced Dataset to Train and Test Deep Learning Flood Algorithms for Sentinel-1*, CVPR Workshops, 2020. Public access and citation instructions establish provenance. The license applicable to the exact v1.1 data used here remains unverified. Confirm dataset reuse and redistribution terms with the provider before release. FloodVision AI code and model weight licensing are separate unresolved decisions. [Dataset citation](https://openaccess.thecvf.com/content_CVPRW_2020/html/w11/Bonafilia_Sen1Floods11_A_Georeferenced_Dataset_to_Train_and_Test_Deep_Learning_CVPRW_2020_paper.html) · [Upstream attribution](https://github.com/cloudtostreet/Sen1Floods11/blob/master/README.md)

## Visual evidence

> **Figure D01 placeholder — redistribution clearance pending.** SAR channels and hand-labeled mask. Saved output, cell index 5.

*Figure D01. Saved output, cell index 5. VV and VH intensities and the corresponding target show the three dataset inputs. One scene is illustrative.* [Source](../ml/notebooks/01_data_exploration.ipynb)

![Geographical split sizes. Counts from the three geographical split CSVs.](assets/dataset/geographical-splits.png)

*Figure D02. Counts from the three geographical split CSVs. Tile count does not measure event diversity.* [Source](../ml/data/splits/geographical/) · [SVG](assets/dataset/geographical-splits.svg)

![Valid-pixel class distribution. Water and non-water shares use valid labeled pixels as the denominator.](assets/dataset/valid-class-distribution.png)

*Figure D03. Water and non-water shares use valid labeled pixels as the denominator. The archived table covers training and validation.* [Source](../research/experiment-results/split_class_distribution.csv) · [SVG](assets/dataset/valid-class-distribution.svg)
