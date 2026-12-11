# Modelle der Sprechertrennung (VBx-Offline) – Namensnennung

Unter `diar_modelle/speaker-diarization/` liegen ausschließlich diese
Dateien aus `FluidInference/speaker-diarization-coreml`, Revision
`df2625ac79a7ac6b65ad868fee6d80f320da4232`:

`Segmentation.mlmodelc`, `FBank.mlmodelc`, `Embedding.mlmodelc`, `PldaRho.mlmodelc`,
`plda-parameters.json`, `xvector-transform.json`, `config.json`, `provenance.json`.

Lizenz: Creative Commons Attribution 4.0 International (CC-BY-4.0),
https://creativecommons.org/licenses/by/4.0/legalcode
(Bereich laut https://huggingface.co/FluidInference/speaker-diarization-coreml/blob/df2625ac79a7ac6b65ad868fee6d80f320da4232/NOTICE.md).

Namensnennung:

- pyannote – `pyannote/speaker-diarization-community-1` (Segmentierung, Pipeline), CC-BY-4.0,
  https://huggingface.co/pyannote/speaker-diarization-community-1
- WeSpeaker – ResNet34-Sprecher-Embedding (VoxCeleb), CC-BY-4.0,
  https://github.com/wenet-e2e/wespeaker
- BUT Speech@FIT (Brno University of Technology) – PLDA- und x-Vektor-Transformation (`plda.npz`, `xvec_transform.npz`), Copyright (c) Brno University of Technology / BUT Speech@FIT, CC-BY-4.0 laut https://huggingface.co/BUT-FIT/diarizen-wavlm-large-s80-md/blob/6285693ddd5b38e8229acb93f864f3d04a82bee1/plda/LICENSE (das übrige Repository steht unter CC-BY-NC-4.0 und wird nicht genutzt)
- Fluid Inference – Core-ML-Konvertierung. Die Dateien sind **modifizierte Core-ML-Konvertierungen**
  der genannten Originale (modified Core ML conversions).

Nicht enthalten: Legacy-Gewichte (`pyannote_segmentation.mlmodelc`, `wespeaker*.mlmodelc`,
Herkunft und Lizenz nicht belegt) sowie Sortformer- oder NVIDIA-Modelle.

Die MIT-Lizenz des Programmcodes gilt nicht für diese Modelle.
