# Which way up is a scanned print

Experiment on choosing the rotation of each front automatically. Status on
2026-12-26: decided, **not built yet**. `photopipe.py` still uses the old heuristic.

## Sample and method

- 74 scanned prints (40 black and white, 34 color), fronts only.
- Each method worked on a copy resized to 1000 px on the long side. It answers with
  one of 0, 90, 180 or 270 degrees clockwise.
- Reference rotations: the ones recorded in the batch files, with the unrecorded ones
  labelled by eye during the experiment.
- The model-based methods were also scored on all four rotations of every print (296
  inputs), so that the result does not depend on how the prints were fed.

## Results

| Method | Scans as fed | All four rotations |
|---|---|---|
| Baseline: always 180 | 18/74 | |
| Current heuristic (date imprint edge, else 180) | 17/74 | |
| YuNet face detection in four rotations | 64/74 | 256/296 |
| Classifier, one view | 72/74 | 291/296 |
| Classifier, averaged over four rotations | **73/74** | **292/296** |

With an acceptance rule (below the threshold the print is left as doubtful):

| Rule | Accepted, as fed | Wrong among accepted | Accepted, four rotations | Wrong among accepted |
|---|---|---|---|---|
| Averaged classifier, probability >= 0.8 | 73/74 | 0 | 292/296 | 0 |
| One view, probability >= 0.9 | 70/74 | 0 | 289/296 | 0 |
| YuNet, strict (evidence share >= 0.75, face confidence >= 0.8) | 46/74 | 0 | 184/296 | 0 |

- The one miss of the averaged classifier has a probability under 0.8, so the rule
  leaves it as doubtful.
- **The 0.8 threshold was tuned on the same prints it is scored on.** Re-measure it on
  the next batch before trusting it.
- The probabilities top out a little above 0.92. A threshold of 0.95 accepts nothing.
- Combining the face detector with the classifier did not beat the averaged classifier
  alone.

## The model

- Source: `DuarteBarbosa/deep-image-orientation-detection` on Hugging Face, MIT
  license. EfficientNetV2 with four classes. Its card reports 98.82% on its own
  validation set.
- File: `orientation_model_v2_0.9882.onnx`, 80.6 MB (80,578,424 bytes).
- Revision: `9bc7687b9fd5152e220084ca23e13e7fa1daec38`.
- SHA-256: `cffe911c1dff47fbfbbd90110aaab9c07134645c460d35b3ae8832079bea91ba`
  (computed on the downloaded file; matches the one Hugging Face lists).

Preprocessing, in order:

1. Convert to RGB.
2. Resize to 416 x 416 with bilinear filtering (the aspect ratio is not kept).
3. Crop the central 384 x 384.
4. Scale to 0..1, then normalise with the ImageNet mean `(0.485, 0.456, 0.406)` and
   standard deviation `(0.229, 0.224, 0.225)`.
5. Arrange as float32 `1 x 3 x 384 x 384`.

The output is four logits; apply softmax. The class is the turn **needed to make the
picture upright**:

| Class | Turn |
|---|---|
| 0 | none |
| 1 | 90 clockwise |
| 2 | 180 |
| 3 | 270 clockwise (90 counter-clockwise) |

So `class * 90` is the clockwise rotation to apply.

Averaging over four rotations: for r in 0, 90, 180 and 270, turn the input r degrees
clockwise, run the model, shift the four probabilities so that class i moves to
`(i + r/90) mod 4`, then take the mean.

## Runtime

- `onnxruntime` on the CPU: about 0.15 s a photo with 4 threads for one view. This is
  an estimate, not a careful benchmark. Averaging runs the model four times.
- A GPU is not worth a second runtime for batches of this size.

## Decision (owner, 2026-12-26)

- Use the classifier averaged over four rotations in place of the current heuristic.
- Never overwrite a rotation the owner set.
- Download the model on demand, pinned by revision and SHA-256. Do not commit it.
- Keep manual rotate buttons on every print.

## Not tried

- A check on prints that were not used to tune the threshold.
- Fine-tuning or quantising the model.
- Other pretrained orientation classifiers.
- Using the writing on the backs as a signal for the front.
