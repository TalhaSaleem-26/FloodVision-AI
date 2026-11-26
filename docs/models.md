# Model architectures

All four implemented CNNs accept VV/VH tensors and emit one raw logit per output pixel. The factory maps experiment configuration names to implementations. Transfer-learning variants adapt the first convolution to two SAR channels. Production loading reconstructs the selected architecture and restores its packaged state dictionary without requesting pretrained weights. [Model factory](../ml/src/floodvision/models/factory.py) · [Model loader](../ml/src/floodvision/inference/model_loader.py)

| Model | Parameters in comparison | Encoder and decoder |
| --- | ---: | --- |
| [Baseline CNN](../ml/src/floodvision/models/baseline_cnn.py) | 434,209 | Pooled convolutional encoder, bottleneck and transposed-convolution decoder without skip concatenations |
| [U-Net](../ml/src/floodvision/models/unet.py) | 482,593 | Convolutional encoder trained from scratch and a decoder that concatenates matching encoder features |
| [ResNet18 U-Net](../ml/src/floodvision/models/resnet_unet.py) | 14,238,145 | Pretrained residual encoder in the experiment, with multiscale skip features and a U-Net-style decoder |
| [MobileNetV3-Small U-Net](../ml/src/floodvision/models/mobilenet_unet.py) | 1,034,057 | Pretrained MobileNetV3-Small encoder in the experiment and a lightweight decoder using depthwise-separable blocks and skips |

Parameter counts describe the reported experiment configurations. Skip connections carry spatial information around the bottleneck. The ResNet variant uses more parameters and measured higher latency. MobileNetV3-Small balanced test IoU and measured latency best among the tested configurations. Transfer learning and architecture changed together for some comparisons, so these runs cannot isolate a transfer-learning effect. [Architecture comparison](../research/experiment-results/architecture_comparison.csv) · [Benchmark results](../research/experiment-results/inference_benchmark.csv)

```mermaid
flowchart LR
    A["VV and VH"] --> B["Encoder features"]
    B --> C["Deep representation"]
    C --> D["Upsampling decoder"]
    B --> E["Matching-scale skips in U-Net variants"]
    E --> D
    D --> F["One logit per pixel"]
```

*Figure A04. The common encoder-decoder abstraction. The Baseline CNN omits the U-Net skip path.* [Model factory](../ml/src/floodvision/models/factory.py)

## Architecture schematics

### Baseline CNN

```mermaid
flowchart TD
    A["VV and VH"] --> B["Encoder blocks and three max pools"]
    B --> C["Bottleneck"]
    C --> D["Three transposed-convolution and refinement stages"]
    D --> E["1 by 1 logit head"]
```

*Figure A05. Three pooled encoder stages feed a bottleneck and three transposed-convolution stages. No encoder skip concatenation is used.* [Source](../ml/src/floodvision/models/baseline_cnn.py)

### U-Net

```mermaid
flowchart TD
    A["VV and VH"] --> B["Encoder stages E1–E3"]
    B --> C["Pooled bottleneck"]
    C --> D["Upsample and decode D3–D1"]
    B -->|Matching-scale concatenation| D
    D --> E["1 by 1 logit head"]
```

*Figure A06. Corresponding encoder maps are concatenated in each of the three decoding stages.* [Source](../ml/src/floodvision/models/unet.py)

### ResNet18 U-Net

```mermaid
flowchart TD
    A["VV and VH"] --> B["Two-channel ResNet stem"]
    B --> C["Max pool and residual stages"]
    C --> D["Decoder with residual and stem skips"]
    B --> D
    D --> E["Transposed convolution and refinement"]
    E --> F["1 by 1 logit head"]
```

*Figure A07. The adapted stem and residual layers feed the decoder. A final learned upsampling stage restores source resolution.* [Source](../ml/src/floodvision/models/resnet_unet.py)

### MobileNetV3-Small U-Net

```mermaid
flowchart TD
    A["VV and VH"] --> B["Adapted MobileNetV3-Small feature stages"]
    B --> C["Channel-reducing bottleneck"]
    C --> D["Lightweight decoder with multiscale skips"]
    B --> D
    D --> E["Bilinear resize and refinement"]
    E --> F["1 by 1 logit head"]
```

*Figure A08. MobileNet features and depthwise-separable decoder blocks are followed by bilinear resizing to source resolution.* [Source](../ml/src/floodvision/models/mobilenet_unet.py)

## Visual evidence

![Architecture efficiency and parameter counts. Compare model parameter counts and FP32 weight-size estimates for the evaluated architectures.](../research/figures/architecture_efficiency_comparison.png)

*Figure E04. Compare model parameter counts and FP32 weight-size estimates for the evaluated architectures. The packaged artifact adds other bundle information.* [Source](../research/experiment-results/architecture_efficiency_comparison.csv) · [Original PDF](../research/figures/architecture_efficiency_comparison.pdf)
