# Datasets

## Main training set: Construction Site Safety (Roboflow)

- Source: Roboflow Universe Projects, "Construction Site Safety" dataset. Licence **CC BY 4.0** (stated on the
  Kaggle mirror's data card). Downloaded in Colab from the Kaggle mirror
  `snehilsanyal/construction-site-safety-image-dataset-roboflow` (YOLO format) with the `KAGGLE_KEY` Colab secret.
- Citation (as requested on the data card): Roboflow Universe Projects, *Construction Site Safety Dataset*, Open Source
  Dataset, Roboflow Universe (universe.roboflow.com/roboflow-universe-projects/construction-site-safety).
- Why this one: it is the only common public PPE set we found that already labels **both** missing items
  (`NO-Hardhat`, `NO-Safety Vest`) as boxes, so it maps 1-to-1 to our 5 classes. SHWD and Hard Hat Workers have
  helmet / head only (no vests); SH17 has `head` + `helmet` + `safety-vest` but no "no vest" box and is
  CC BY-NC-SA 4.0 (Ahmad & Rahimi, arXiv 2407.04590). These can be added later for more `no_helmet` examples.

### Class mapping

| Source class | Our class |
|---|---|
| Person | person |
| Hardhat | helmet |
| NO-Hardhat | no_helmet |
| Safety Vest | vest |
| NO-Safety Vest | no_vest |
| Mask, NO-Mask, Safety Cone, machinery, vehicle | dropped |

### What we found when preparing it (Colab runs, 17 Dec 2026)

- 2,801 labelled images (Roboflow's own split: train 2,605 / valid 114 / test 82), but only **700 original photos**.
  Roboflow's **train** export is made of augmented **mosaics**: 4 photos stitched 2x2, with black cut-out squares
  (checked by eye in Colab). One source photo can appear inside several mosaics under other file names, so neither
  the file name nor a dHash can tell which photos a mosaic contains. Roboflow's **valid / test** exports are clean
  single photos that were split off *before* augmentation.
- Quality checks: 24 images without a label file (prediction images of the Kaggle uploader's own run, skipped),
  122 images with none of our 5 classes (kept as background), 2 tiny boxes dropped, 1 duplicate box dropped,
  no out-of-image boxes, no polygon labels.
- Grouping: copies of one photo (`<name>_jpg.rf.<hash>.jpg`) + near-duplicates (64-bit dHash, distance <= 6;
  5 pairs) -> 695 groups, largest group 10 images.

**Split v2 (used for the results; `docs/results/colab_d1_v2/prep/prep_report_v2.json`)**

- **test = Roboflow's 196 clean valid + test photos** (never used inside a train mosaic).
- 40 training mosaics were dropped because their group also held a test photo.
- train / val = the remaining training mosaics, split by group (val = 15%), chosen among 300 random shuffles
  (seed 176): every class's share in val is within 0.3 points of 15%.
- Note: the test set is small (196 images, 110 `no_helmet` boxes), so its recall numbers have a margin of a few
  points. Test photos are clean photos while training used mosaics: a mild domain difference, closer to real video.

| Split | Images | person | helmet | no_helmet | vest | no_vest |
|---|---|---|---|---|---|---|
| train | 2,180 | 7,984 | 2,626 | 1,944 | 2,531 | 3,315 |
| val | 385 | 1,412 | 459 | 336 | 455 | 589 |
| test | 196 | 340 | 189 | 110 | 102 | 196 |

**Split v1 (first run, LEAKY, kept for reference only; `docs/results/colab_d1/`)**: a random 70 / 15 / 15 group
split over all 2,801 images. Its test set held 385 training mosaics (plus 26 + 11 clean photos), and the source
photos inside those mosaics can also appear in training mosaics, so v1 test scores are likely too optimistic.
v1 counts: train 1,958 / val 421 / test 422 images.

### Class imbalance

- By images, the set is fairly balanced. Each PPE class appears in 50-72% of v2 training images (helmet 0.50,
  no_helmet 0.54, vest 0.50, no_vest 0.72), and person in 97%.
- By boxes, `person` is 4x `no_helmet` (v2 train 7,984 vs 1,944), which is normal for detection (one person, at most one
  helmet-status box).
- We applied **repeat-factor sampling** (Gupta, Dollar & Girshick, 2019, LVIS) with threshold t = 0.3: every class
  is above the threshold, so the repeat factor is 1.0 for all classes and no image is repeated. In other words, the
  measured imbalance did not call for resampling. Augmentation: Roboflow's stored augmented copies (in train only after
  our split) + Ultralytics' default mosaic / HSV / flip / scale augmentation.
- Because `no_helmet` recall matters most, the operating confidence is chosen for recall (0.25 by default) and
  per-class recall is reported at that threshold. If `no_helmet` recall stays below 0.85, next step = class-weighted
  loss or more `no_helmet` data (SH17 heads without helmet).

## Local "recreated scenes" subset (>= 100 frames)

- User's choice (17 Dec 2026): frames from free **Pexels** construction videos (Pexels licence, free to use), not own
  site footage. 14 clips in `local_dataset/raw_videos/`, 102 frames extracted (1 frame / 1.2 s, max 9 per clip,
  near-duplicates skipped, max 1280 px wide): `local_dataset/images/` + `manifest.csv` (frame -> clip, time, URL).
- Pre-labelled by the trained detector (`tools/prelabel.py`) -> **must be checked and corrected by a person** (CVAT or
  Roboflow) before it counts as labelled data.
  - Current pre-labels: RT-DETR-L v2 at conf 0.45, chosen because RT-DETR is the more accurate model and 0.45 is
    about its precision-0.85 threshold.
  - Boxes: person 197, helmet 152, no_helmet 1, vest 109, no_vest 57.
  - They replace the first pre-labels made with YOLO11s v1 at conf 0.25 (person 172, helmet 132, no_helmet 3,
    vest 105, no_vest 49).
  - Expect missing orange vests. Example: `preview/pexels_19832492_t006.0.jpg`, where the front worker's orange vest
    has no box.
  - Almost no `no_helmet` boxes: the Pexels clips show mostly helmeted workers, so this subset tests helmet / vest /
    person more than `no_helmet`. The 3 pipeline test clips in `samples/` are different clips (kept out).
