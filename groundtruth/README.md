# DROID ground-truth check

Checks the auditor's video -> state offset estimate against the hardware timestamps in the raw DROID `trajectory.h5` files (`gs://gresearch/robotics/droid_raw/1.0.1`). The write-up is `../report/ground_truth_en.md`.

Run from this folder. `data/` and `lr/` are downloads and are not in the repository.

```
python pick_eps.py data/picks.json            # 13 labs x success/failure x 2, seed 20261229
python fetch.py data/picks.json data           # h5 + metadata + mono MP4 (about 1.2 GB)
python gt_analyze.py data data/gt_results.json # ground truth vs the auditor (raw MP4)
python gt_agg.py data/gt_results.json          # aggregate
python match_lr.py data lr/match.json          # candidate matching episodes in cadene/droid_1.0.1 (camera extrinsics, length)
python verify_lr.py lr/match.json data lr/pq   # confirm with joint values, measure the row shift
python lr_compare.py lr/match.json data lr/vid lr/lr_results.json  # frame pairing and estimate on the converted videos
python variants.py data data/variants.json     # estimates with modified state signals (looking for the cause)
python sat_test.py data                        # motion energy saturation test
```

The outputs used in the report are copied to `../report/gt/` (`droid_gt_results.json`, `droid_gt_agg.txt`, `droid_lerobot_*.json`, `droid_variants.json`, `droid_saturation.txt`, `droid_picks.json`).
