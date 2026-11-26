# Literature review plan

Build a targeted, reproducible related-work search. Record the database, exact query, date, inclusion decision, and primary publisher or preprint page. Prefer studies that report input modalities, geographical partitions, label definitions and metric denominators. Comparisons require matched protocols and a distinction between water segmentation and flood-change detection.

| Topic | Review question | Suggested search terms |
| --- | --- | --- |
| Sentinel-1 SAR | What acquisition and preprocessing factors affect water observability? | Sentinel-1 IW GRD VV VH surface water backscatter layover shadow |
| Sen1Floods11 | Which label subsets, releases and geographical partitions are used? | Sen1Floods11 HandLabeled event split ground truth |
| SAR water and flood segmentation | How do studies distinguish surface water from newly inundated land? | SAR flood extent permanent water change detection temporal reference |
| U-Net and ResNet | How do skip connections or residual encoders affect dense segmentation? | U-Net ResNet18 SAR segmentation encoder decoder skip connections |
| MobileNetV3 and lightweight segmentation | Which comparisons control task, parameter size and inference host? | MobileNetV3 Small segmentation latency hardware resource comparison |
| Transfer learning | When does RGB pretraining help two-channel SAR models? | ImageNet initialization SAR adaptation dual polarization transfer learning |
| Geographical domain shift | How is event-level independence evaluated? | SAR segmentation leave one flood event out geographic domain generalization |
| Class imbalance and losses | How do overlap losses and weighting affect rare water detection? | binary cross entropy Dice weighted loss rare water precision recall |

## Verified starting references

- Bonafilia, Tellman, Anderson and Issenberg (2020). Sen1Floods11. [CVPR Workshops proceedings](https://openaccess.thecvf.com/CVPR2020_workshops/CVPR2020_w11)
- Ronneberger, Fischer and Brox (2015). U-Net. [Author preprint](https://arxiv.org/abs/1505.04597)
- He, Zhang, Ren and Sun (2016). Deep Residual Learning for Image Recognition. [CVPR proceedings](https://openaccess.thecvf.com/content_cvpr_2016/html/He_Deep_Residual_Learning_CVPR_2016_paper.html)
- Howard et al. (2019). Searching for MobileNetV3. [ICCV paper](https://openaccess.thecvf.com/content_ICCV_2019/papers/Howard_Searching_for_MobileNetV3_ICCV_2019_paper.pdf)

Sentinel-1 acquisition physics, independent SAR methods, domain generalization, transfer learning, and imbalance-sensitive objectives still need direct source review. Add a reference only after verifying bibliographic details and checking that it supports the claim. The four seed references support dataset provenance and architecture lineage. They do not establish methodological novelty or a state-of-the-art comparison.
