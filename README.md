# robot-sync-audit

robot-sync-audit measures how well camera images, robot state and actions line up in time in [LeRobot](https://github.com/huggingface/lerobot)-format robot datasets, from the parquet rows and the decoded video. On 197 public datasets (December 2026), the image lagged `observation.state` in 82% of the 260 cameras we could measure (median 43 ms).

It reports these per dataset, all estimated from the data itself:

- Video lag: how much later each camera image is than `observation.state` in the same row, with a 90% range and a suggested frame shift.
- Command → state lag: the lag at which changes in `action` best match changes in `observation.state`.
- Copied state: whether `observation.state` is just `action` copied over, or `action` from one or two frames earlier.
- Timestamp source: whether `timestamp` is just `frame_index / fps`.
- Other signal problems: repeated video frames while the robot moves, state frozen while commands change, one-frame spikes, black frames, quaternion sign flips, per-episode statistics that do not match the data.

Results for 197 public datasets: https://huggingface.co/spaces/physiki/robot-sync-audit

## Results on 197 public datasets (2026-12-29)

Sample: the 100 most downloaded and 100 random datasets tagged `LeRobot` on the Hub (91,036 at the time), excluding gated, simulated and human-video datasets. 197 of 200 could be measured; the other 3 failed on broken files.

| Finding | Number |
|---|---|
| `timestamp` equals `frame_index / fps` (within 0.5 ms) | 196 of 197 |
| Cameras where the image lags the state | 82% of 260 cameras with an estimate |
| Median video lag | 43 ms (1.1 frames) |
| SO-100/101 arms, median video lag | 1.47 frames, about 49 ms (95 cameras) |
| `observation.state` copies `action` | 42 datasets (21%), 33 of them from one organisation |
| Median command → state lag | 107 ms over 101 datasets |
| At least one other signal problem | 63% |

Per-dataset numbers: `report/results_en.csv` (the table behind the Space) and `report/summary.csv` (every measured column). The full write-up with all tables is `report/summary_en.md`; the Korean original is in `report/ko/`. Raw per-dataset outputs are in `results/`.

## Unitree UnifoLM-WBT-Dataset V3.0 (2027-01-02)

[`wbt_v3/`](wbt_v3/) measures the same thing on Unitree's 213-task G1 teleoperation dataset, with a method made for a robot that walks. The image is late at every camera position measured, and in the Dex1 gripper tasks the head camera trails the robot state by about 177 ms.

## Install and run

Python 3.10+.

```bash
git clone https://github.com/physiki/robot-sync-audit
cd robot-sync-audit
pip install -r requirements.txt

python audit.py lerobot/svla_so101_pickplace --out results/   # one dataset -> results/<owner>__<name>.json
python validate.py lerobot/svla_so101_pickplace --out validation.json   # inject known delays, check that they are recovered
```

Only public datasets, no Hugging Face token. The script samples episodes (see below) and deletes what it downloaded when it finishes. In our run a dataset took about 80 seconds (median; quartiles 30 seconds to 2 minutes), mostly downloading and decoding video.

To reproduce the 197-dataset run with the same seed and target list:

```bash
python select_targets.py         # lists/targets.jsonl from the Hub snapshot lists/all_lerobot.jsonl.gz (seed 20261229)
python run_all.py --jobs 3       # resumable
python summarize.py              # report/summary.csv, report/stats.json
python gen_report.py             # tables in report/summary_en.md
```

## Method

- Sampling. LeRobot v3.0: the first 50 episodes of the first data file. v2.x: 24 episodes spread over the dataset. At most two cameras (one fixed and one wrist camera when available), at most 500 MB and 15,000 frames per camera.
- Video lag. Each frame is converted to grey and scaled to 160 px wide; the mean absolute difference between consecutive frames is the frame-difference energy. On the robot side, joint velocities are standardised per joint and combined into one speed. Both signals are smoothed with a 33 ms Gaussian and cross-correlated over ±0.5 s; the peak, refined by parabolic interpolation, is the lag for that episode. A dataset's number is the median over episodes. Positive means the image is late.
- Command → state lag. The same cross-correlation on Δaction and Δstate, joint by joint (−0.2 s to +1 s), averaged over joints, gripper excluded.
- No number is given when the correlation is below 0.3, the peak sits at the edge of the search window, or fewer than three episodes give an estimate.
- Copied state. The dataset is flagged, and no command → state lag is reported, when `observation.state` equals `action` (or `action` one or two frames earlier) in more than 90% of rows, or for at least half of the moving joints, or when the lag is an exact whole number of frames with almost no spread between episodes.

## Validation

Injected delays. On four datasets (SO-101, SO-100, ALOHA at 50 fps, Agilex) we shifted the state or the video by −5 to +5 frames, including half frames, and re-estimated. The dataset-level estimate moved by the injected amount to within 0.25 frames (5 ms), mostly within 0.1 frames. This shows the estimator follows changes in lag. It does not show that the absolute value is right.

Hardware timestamps (DROID). The raw DROID release keeps, per step, the time the robot state was read and the time each ZED camera frame arrived. On 49 episodes from 13 labs:

| | Video lag |
|---|---|
| True lag, lower bound (frame arrival over USB) | 16 ms |
| True lag, DROID's own capture estimate (arrival − 41 ms) | 57 ms |
| Estimator, fixed cameras (84 camera-episodes) | 32 ms |
| Estimator, wrist cameras (47 camera-episodes) | −2 ms |

On fixed cameras the estimator reads 32 ms, inside the true range (16 to 57 ms); on wrist cameras it reads low (−2 ms). So the published numbers are more likely too small than inflated. All three cameras share the same timing (within 3 ms), yet the estimator reads wrist cameras 34 ms lower than fixed ones. Single fixed-camera episodes were off by more than one frame in 23 to 29% of cases, which is why only medians over episodes are reported. We found the same episodes in the LeRobot conversion `cadene/droid_1.0.1`: identical joint values, no row offset, same frame pairing, so the conversion added no misalignment. Details and scripts: `report/ground_truth_en.md`, `groundtruth/`.

## Limitations

- On robots whose body moves (humanoids, mobile bases), wrist-camera lag from this method can be tens of milliseconds off. It was roughly 25 to 75 ms off in a simulated G1. `wbt_v3/lag.py` handles that case for the G1.
- Absolute video lag carries roughly ±30 ms of systematic error on fixed cameras (one frame at 30 fps). Wrist cameras can read 20 to 60 ms low. This was measured on one hardware setup (Franka, ZED cameras, 15 Hz teleoperation) and may differ elsewhere.
- Camera-to-camera differences under about 40 ms are within the estimator's error.
- Frame-difference energy picks up anything that moves: a teleoperator's hands or leader arm, other people, objects that keep sliding after a push, camera shake, auto-exposure.
- Command → state lag is not transport delay. In DROID the 226 ms figure is one step of recording order (the command for row t is sent after state t is read) plus about 160 ms of servo response.
- `action` means different things in different datasets (leader-arm joints, Cartesian targets, deltas). Cartesian-target datasets give much longer and weaker command → state peaks.
- Sampling can miss problems limited to some recording sessions.
- Milliseconds use the fps in `meta/info.json`. DROID declares 15 fps but runs at 14.3 Hz, so its ms values are 5% low.

## Related work

- RoboAudit (https://github.com/parkjb0826/roboaudit, by jbpark0826) runs rule-based checks on LeRobot datasets and gives a 100-point score with keep / review / exclude episode lists. Its Report Cards #02 on the Hugging Face forum (https://discuss.huggingface.co/t/report-cards-02-ten-public-lerobot-datasets-audited-every-timestamp-is-a-grid/191969) already found `frame_index / fps` grid timestamps in 10 of 10 datasets. This project counts the same thing over 197 datasets and adds measured lags in milliseconds and a hardware-timestamp check.
- Copied `observation.state` has also been reported in individual dataset discussions on the Hub.

## How this was made

AI is moving so fast that I skipped studying the classic methods first and asked an AI coding agent to measure this. I handed it over at 1:40 am on 2026-12-29, and a little after 4 the results for 197 datasets were waiting. The code was written with that agent. Every number in this README comes from `report/summary.csv`, `report/stats.json` or `report/ground_truth_en.md`.

## FAQ

### Do LeRobot dataset timestamps reflect real capture time?

In our sample, no. In 196 of 197 public LeRobot datasets the `timestamp` column equals `frame_index / fps` to within 0.5 ms, and the remaining one is the same computed grid with frames cut out, so jitter and dropped frames during recording leave no trace in the data.

### How much does the camera image lag `observation.state` in LeRobot datasets?

In 82% of the 260 cameras we could measure, the image was later than `observation.state` in the same row, with a median lag of 43 ms (1.1 frames). On SO-100/101 arms the median was 1.47 frames, about 49 ms, over 95 cameras.

### Is `observation.state` sometimes just a copy of `action`?

Yes. In 42 of 197 public LeRobot datasets (21%), `observation.state` equals `action` or `action` from one or two frames earlier, so a policy trained on them never sees a measured robot position. 33 of the 42 come from one organisation.

### What is the command → state lag in LeRobot datasets?

The median is 107 ms over the 101 datasets where it could be estimated (quartiles 94 to 151 ms). It is mostly not transport delay: in DROID, 67 ms of the 226 ms comes from recording order and about 160 ms from the servos following the target.

### How accurate are these numbers?

Injected delays of −5 to +5 frames on four datasets were recovered to within 0.25 frames (5 ms). Against DROID hardware timestamps (49 episodes, 13 labs) the true video lag is 16 to 57 ms, and the estimator read 32 ms on fixed cameras and −2 ms on wrist cameras, so the published lags are more likely too small than inflated.

### Which datasets were audited?

The 100 most downloaded and 100 random datasets tagged `LeRobot` on the Hugging Face Hub on 2026-12-29 (91,036 at the time), without gated, simulated or human-video datasets. 197 of the 200 could be measured, and every one has its own row on the [results page](https://huggingface.co/spaces/physiki/robot-sync-audit).

### How do I check my own LeRobot dataset?

Run `python audit.py <user>/<dataset> --out results/` after `pip install -r requirements.txt`. It works on public datasets without a token, took about 80 seconds per dataset (median) in our run, and reports the video lag per camera with a 90% range and a suggested frame shift.

### Who made this?

Hyungsik Um (엄형식), who goes by physiki: [GitHub](https://github.com/physiki), [Hugging Face](https://huggingface.co/physiki), [X @physiki_ai](https://x.com/physiki_ai), [LinkedIn](https://www.linkedin.com/in/physiki), [physiki.github.io](https://physiki.github.io). The measurement code was written with an AI coding agent.

## Citation

```bibtex
@misc{um2026robotsyncaudit,
  author = {Hyungsik Um},
  title  = {Timing audit of public LeRobot datasets},
  year   = {2026},
  url    = {https://github.com/physiki/robot-sync-audit}
}
```

## License

Apache-2.0 for the code. The per-dataset results describe public datasets under their own licenses; no dataset content is redistributed here.

Hyungsik Um (physiki) · https://physiki.github.io
