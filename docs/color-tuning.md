# Color tuning

Reference for the Color step of the `photopipe-batch` skill. The skill has the steps;
this file has the method and the lessons from the first real batch (b002). The scans
are never touched: the fix is a recipe applied to a copy.

## Method

1. **Pick a test photo** with the owner: a print with something that should be
   neutral (white, gray) and a known date. The owner may skip the step.
2. **Propose from two sources.**
   - An AI reading of the photo's colors, given its date (or the owner's date), saying
     which drift is expected for that era and film. It is a starting point only.
   - The owner's eye. How it looks on their screen decides.
3. **Rounds.** Show 3 variants in a single image, labelled A, B, C. The owner picks
   one. Make another 3 around the pick (smaller steps each round). Repeat until the
   owner says "this one". Do not stop after a fixed number of rounds.
4. **Apply** the chosen recipe to the batch, build a contact sheet with originals and
   corrected side by side, and look at it before showing it. Make the corrected image
   the default on the review page.

## Lessons from b002

- **Tune per development batch (one roll or one lab run), not per scan batch.** One
  recipe that fixed prints from two years left prints from another roll violet,
  because that roll had no real whites to anchor on. Ask which prints share a
  roll, and test one print from each group.
- **Let the owner name the neutral reference by hand.** A large white object they
  point out (a white bathtub in b002's test print) beat any automatic choice.
  Sample from boxes the owner agrees with, on the print as it will be shown.
- **Desaturate reds and magentas separately.** Do it as its own adjustment, not as part
  of the white balance. Reducing red globally tinted white tiles green.
- **Always work on the rotated image.** Fixed sample boxes pointed at the wrong area
  once the print was turned upright, and the numbers were wrong. Rotate first, then
  sample.
- **Keep recipes as data**, not as one-off scripts: a list of parameters (per-channel
  gain or levels, red/magenta saturation) that can be shown, varied and reapplied.
