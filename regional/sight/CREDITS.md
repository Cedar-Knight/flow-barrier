# Tidal Sight 3.0 | Local components

This independent Windows mod uses a separately installed copy of Cities: Skylines and the built-in Fix the Traffic scenario. The player supplies the game and its expansion. The distribution contains no game assembly, vehicle mesh, map, save or workshop package. It does not include a training corpus. Tidal generates the divider, signs, road markings and camera housing at run time.

## Detector and control

The included **units02** detector was trained on game renders from Fix the Traffic and Ferry Empire. City of Gardens was used for development. The model, tracker and control code were written for this project. The point-based detector draws on [Objects as Points](https://arxiv.org/abs/1904.07850). The two confidence passes follow the association principle in [ByteTrack](https://arxiv.org/abs/2110.06864). SciPy solves the assignment. The [YOLOX-Nano](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0) model was used only for an offline comparison. Its weights and code are absent from the camera package.

The model consumes one finite road view at a time. The public package uses the CPU implementation in ONNX Runtime and, on a compatible computer, the Intel NPU implementation in OpenVINO. A separate trainer uses PyTorch. The package does not require it.

## Local runtime

[components.json](engine/components.json) names the builds and sources. [inventory.csv](engine/inventory.csv) records every bundled runtime file except the inventory itself. The outer SHA256.txt covers the inventory too. Original notices in the listed folders accompany this distribution.

| Component | Build | Included notices |
|---|---|---|
| [CPython embedded](https://www.python.org/downloads/windows/) | 3.13.17 x64 | [Python and bundled components](engine/LICENSE.txt) |
| [NumPy](https://numpy.org/) | 2.2.6 | [License and libraries](engine/vendor/numpy-2.2.6.dist-info/LICENSE.txt) |
| [SciPy](https://scipy.org/) | 1.16.3 | [License and libraries](engine/vendor/scipy-1.16.3.dist-info/LICENSE.txt) |
| [OpenCV headless](https://github.com/opencv/opencv-python) | 4.12.0.88 | [Wheel](engine/vendor/cv2/LICENSE.txt) and [third parties](engine/vendor/cv2/LICENSE-3RD-PARTY.txt) |
| [ONNX Runtime](https://onnxruntime.ai/) | 1.23.2 | [MIT](engine/vendor/onnxruntime/LICENSE) and [third parties](engine/vendor/onnxruntime/ThirdPartyNotices.txt) |
| [OpenVINO](https://github.com/openvinotoolkit/openvino) | 2026.5.1, build 23908 | [Apache 2.0](engine/vendor/openvino-2026.5.1.dist-info/licenses/LICENSE) |
| packaging | 26.4 | [License options](engine/vendor/packaging-26.4.dist-info/licenses/LICENSE) |
| coloredlogs | 15.0.1 | [MIT](engine/vendor/coloredlogs-15.0.1.dist-info/LICENSE.txt) |
| humanfriendly | 10.1 | [MIT](engine/vendor/humanfriendly-10.1.dist-info/LICENSE.txt) |
| FlatBuffers | 26.12.11 | [Apache 2.0](engine/vendor/flatbuffers-26.12.11.dist-info/licenses/LICENSE) |
| Protocol Buffers | 7.37.0 | [BSD](engine/vendor/protobuf-7.37.0.dist-info/LICENSE) |

The offline interpreter has a private path file. Tests, sample ONNX graphs, headers, caches, stubs and the OpenCV video codec plug-in are omitted. OpenVINO is limited to the deployment subset with its NPU plug-in, bindings, TBB and model readers. These changes and exact hashes are documented by the build scripts. No NPU driver is installed by the mod. The software runs locally and sends no images to an external service.
