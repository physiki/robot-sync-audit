# Checking the audit against DROID ground-truth timestamps

2026-12-29 · 52 episodes of raw DROID 1.0.1 (13 labs, 26 successful, 26 failed); estimates use the 49 with more than 30 steps · scripts `groundtruth/`, results `report/gt/`

## Findings

1. **In DROID, video really does lag the state.** The robot state was read 57 ms after the camera frame capture time estimated by the DROID code (per-episode medians 54.5 to 59 ms), and 16 ms after the time the ZED took the frame off USB. The real capture happens before the USB time, so the video lags the state by at least 16 ms, and by 57 ms according to DROID's estimate, which is 0.85 frames at 15 fps. The 3 cameras differed from each other by 3 ms or less, and this held in all 13 labs. The direction in the first-pass report, "video lags the state", agrees with the hardware timestamps.
2. **The audit read this offset low.** On the same 49 episodes, the 2 fixed cameras (84 camera-episodes) gave a median of 32 ms and the wrist camera (47) a median of −2 ms. Against DROID's 57 ms estimate, fixed cameras come up 26 ms (0.4 frames) short and the wrist camera 60 ms (0.9 frames) short. Against the 16 ms lower bound, fixed cameras overshoot by 15 ms and the wrist camera falls 19 ms short. At the dataset level (median over episodes) the error stays within 1 frame (67 ms), but the wrist camera is biased low by close to 1 frame.
3. **Single episodes are often wrong.** For fixed cameras, 23 to 29% of episodes were off from the ground truth by more than 1 frame (−136 to +468 ms). A dataset median from 24 episodes also moves with a standard deviation of 8 to 12 ms each time the episodes are resampled (4 ms for the wrist camera).
4. **The audit gives different values for cameras with the same timing.** The real timing difference between the wrist and fixed cameras is 3 ms or less, yet the audit values were 34 ms apart. So the first-pass claim that "two cameras in the same dataset differ by a median of 24 ms" cannot be told apart from audit error. I removed that sentence from the findings.
5. **The LeRobot conversion (cadene/droid_1.0.1) added no offset.** I found all 52 episodes. The joint values matched the h5 files exactly (maximum difference 0), and the row shift was 0. The video frame pairing also matched the raw MP4s: 146 of the 147 cameras had a shift of 0, and the remaining 1 could not be determined. The audit values measured on the conversion (fixed 26 ms, wrist −1 ms) do not differ from those on the raw data. The real offset in the converted DROID is the same 16 to 57 ms as in the raw data, but the hardware timestamps of the raw data did not survive the conversion.
6. **One frame of the 226 ms command → state lag comes from recording order.** DROID reads the state of row i and sends the command of row i to the robot 67 ms later. The next state is read 4 ms after that, so about 67 ms of the audit's 226 ms (3.4 frames) is due to recording order. The remaining ~160 ms is the time the robot controller takes to follow the target, and communication latency is only a few ms.

## Effect on the first-pass findings

| First-pass finding | Changed? | What changed |
|---|---|---|
| 1. timestamp is computed | Unchanged | Added the DROID case: the raw data has per-frame hardware timestamps, but the conversion does not keep them |
| 2. Video lags the state (median 43 ms) | Direction unchanged, size given as a range | On DROID, which has hardware timestamps, the audit read the offset low and did not inflate it. Absolute values get a systematic error of about ±30 ms for fixed cameras, and the report notes that wrist cameras can read 20 to 60 ms low |
| 2. Two cameras differ by a median of 24 ms | **Removed** | On DROID the audit gave a 34 ms difference between cameras whose real difference is 3 ms or less |
| 2. "Over 1 frame: 59%, over 2 frames: 27%" | Softer wording | ±30 ms is ±1 frame at 30 fps. The shares are given as estimates only |
| 4. Command → state 107 ms | Interpretation added | Mostly 1 frame of recording order + servo following time; communication latency is small (based on DROID) |
| 3, 5, 6 | No effect | These findings do not use video timing |
| Per-dataset correction values | Given with a range | Shown with a bootstrap 90% range and the systematic error, with a note to check by eye |

## What the ground-truth times are (checked in the DROID code)

This is what I confirmed in the DROID collection code (github.com/droid-dataset/droid, `main`).

- Order within one step (`droid/trajectory_utils/misc.py` `collect_trajectory`): `step_start` → `get_observation()` → `policy_start` → `sleep_start` → sleep to keep the period → `control_start` → `step_end`. `get_observation()` reads the robot state first, then the 3 cameras one after another. At `policy_start` the VR controller produces the command, and at `control_start` that command is sent to the robot.
- `robot_state/read_start` and `read_end`: the times the laptop requested and received the robot state (`time.time_ns() // 1e6`, `droid/robot_env.py` `get_state`). This took 2 to 5 ms, and I took the midpoint as the state time (±2 ms).
- `robot_state/robot_timestamp_seconds·nanos`: this comes from the clock of the robot-side computer (NUC), which is off from the laptop clock by up to several seconds depending on the lab, so I did not use it as ground truth.
- `cameras/<serial>_frame_received`: ZED SDK `get_timestamp(TIME_REFERENCE.IMAGE)`. According to the Stereolabs documentation, this is the time the frame was taken out of the USB stream, stamped with the host clock. It is later than the time the sensor actually received the light. A Stereolabs staff member answered on their forum that it can be up to about 4 frames late because of USB buffering.
- `cameras/<serial>_estimated_capture` = `frame_received − latency`, where `latency = int(2.5 × 1000 / camera_fps)` = 41 ms (`droid/camera_utils/camera_readers/zed_camera.py`). The cameras ran at 60 fps during collection. DROID hard-codes this as an estimate; it is not measured. The difference was 41 ms in all 52 episodes.
- `cameras/<serial>_read_start·read_end`: the times before and after `grab()`. `grab()` returns the latest frame in the buffer, and that frame had arrived 23 ms (median) before the read started.
- Video `recordings/MP4/<serial>.mp4`: left eye, 1280×720 h264. The pts are written at 60 fps, so they are not real times. The frame count is usually 1 less than the step count: 50 of 52 episodes, while in the other 2 the difference is 0 and 2. I extracted 220 frame times from the SVO file of one episode and matched them to `frame_received` in the h5: frame i = step i, and only the last step had no video. The DROID loader (`recorded_multi_camera_wrapper.py`) also reads the frame number as the step number.
- So the ground-truth offset is **state read time (midpoint) − frame capture time**. Positive means the video is late, the same sign as the audit.

## Numbers

### Ground truth (147 camera-episodes, 49 episodes with more than 30 steps)

| Capture time reference | Median ms | Quartiles ms | Range of episode medians ms |
|---|---|---|---|
| DROID estimated capture (`estimated_capture`) | 57.0 | 56.2 to 57.5 | 54.5 to 59.0 |
| ZED USB time (`frame_received`) | 16.0 | 15.2 to 16.5 | 13.5 to 18.0 |

- Step-to-step spread within one episode (p5 to p95) was 46 to 68 ms. The camera runs at 60 fps and a step takes 70 ms, so the age of the latest frame fetched varies between 0 and 17 ms.
- Difference between cameras within the same episode: at most 2.8 ms.
- Actual step period: 70 ms (14.3 Hz). `info.json` says 15 fps.

### Audit vs ground truth (same 49 episodes, raw MP4 + h5, 7 joints and gripper)

I used the audit functions (`audit.speed_norm`, `audit.video_lag_episode`) unchanged. Row i = step i = frame i, and ms were converted with the `info.json` fps (15), as the audit does.

| Camera | Determined | Audit median ms | Quartiles ms | Median error (truth 57) | Median error (lower bound 16) | Episodes off by more than 1 frame (vs 57 / 16) |
|---|---|---|---|---|---|---|
| Wrist (ZED Mini) | 47/52 | −1.9 | −16.2 to 5.9 | −59.9 | −18.9 | 36% / 6% |
| 2 fixed (ZED 2) | 84/104 | 31.8 | 3.4 to 63.2 | −26.2 | +14.8 | 29% / 23% |

The undetermined ones include 3 episodes (9 cameras) with fewer than 30 steps.

To see the spread at the dataset level, I resampled episodes and computed the median 4,000 times.

| Episodes | Wrist SD | Fixed ext1 SD | Fixed ext2 SD | Difference between the two fixed cameras (truly 0), median / 90% |
|---|---|---|---|---|
| 24 | 4.2 ms | 12.0 ms | 8.3 ms | 10.6 / 27.6 ms |
| 50 | 3.3 ms | 9.6 ms | 6.1 ms | |

### Comparison with the conversion (cadene/droid_1.0.1)

- Matching: I picked candidates from `meta/episodes_stats.jsonl` with two conditions, camera extrinsics (ext1, ext2) equal to the raw metadata and a length equal to the raw step count minus 0 to 2. Then I matched the `observation.state` joint values in the candidate parquet against the h5.
- All 52 were matched. The maximum joint-value difference was 0, the row shift was 0, and `collector_id` matched too. In 50 of 52, the conversion is 1 row shorter than the raw data: the last step, which has no video, was dropped.
- Video pairing: cross-correlating the frame-difference signals of the converted video (320×180 AV1) and the raw MP4 gave a shift of 0 for 146 of the 147 cameras across 49 episodes (median correlation 0.96). The remaining 1 showed a nearly static scene, the two signals correlated at only 0.13, and the pairing could not be determined.
- Audit values measured on the conversion: fixed 25.5 ms (80 cameras), wrist −1.0 ms (46 cameras). In the first-pass audit (24 episodes) they were ext1 25.0 ms and wrist −14.6 ms.
- Side note: the `date` field in this conversion holds the collector id instead of a date. In all 52 it equals `collector_id`.

### Looking for the cause: estimates with different state signals

| State signal matched to the video | Wrist median ms | Fixed median ms |
|---|---|---|
| 7 joints + gripper (audit default) | −1.9 | 31.8 |
| 7 joints only | −6.3 | 33.7 |
| End-effector position and orientation velocity | 4.3 | 47.0 |
| End-effector position velocity only | −1.8 | 25.7 |
| Shoulder and elbow joints (0 to 3) | −12.7 | 20.7 |
| Wrist joints (4 to 6) | 6.1 | 52.1 |
| Linear combination with fitted per-joint weights (NNLS) | −3.9 | 19.7 |
| Converted video and state (default) | −1.0 | 25.5 |

In the wrist camera the whole scene moves, so the difference fills up easily. I also checked whether the video difference saturates.

| Video difference computation | Wrist median ms | Fixed median ms |
|---|---|---|
| Width 160px (audit default) | −1.9 | 32.8 |
| Width 40px | −0.8 | 22.3 |
| Width 16px | −2.3 | 22.7 |
| √ of speed | 1.5 | 31.6 |
| Speed squared | −8.2 | 41.0 |
| log of video difference | −3.5 | 32.9 |

The wrist camera stayed at −8 to +2 ms whatever I changed, so saturation is not the cause.

## Why the audit is off

### What I found

- The low wrist values do not come from the state signal or from saturation. With any state signal they stayed within −13 to +6 ms. Removing the gripper or changing the video resolution or signal shape kept them within −8 to +2 ms. I do not know the cause yet.
- Fixed cameras move a lot with the signal used and with the scene. They ranged over 20 to 52 ms depending on the state signal and scattered over −136 to +468 ms by episode. Per-lab medians spread from −5 to 113 ms. With 4 episodes per lab, these values include sampling noise.
- The correlation peak is broad. At 15 fps, teleoperated motion is slow and smooth, so the correlation curve is almost flat over 0 to 3 frames (for example 0.75, 0.77, 0.80, 0.78). Noise easily moves the peak position.
- A cross-check that re-aligns the state to the ground-truth times was not usable. Frame intervals alternate between 67 ms and 83 ms (4 and 5 camera frames), and that pattern is imprinted on the video difference signal. Interpolating the state at the real capture times puts the same pattern on the state side, which creates a false peak at a shift of 0, so I did not use this result in the findings.

### Not checked

- Fixed-camera views often show the person teleoperating with VR, and objects that move late after the robot pushes them. The person moves before the robot and the objects after it, so when both mix into the video difference the estimate is pulled both ways. I did not test cropping the frame to the robot.
- The real buffering may differ between the ZED Mini (wrist) and the ZED 2 (fixed). DROID uses the same constant (41 ms) for both, so the h5 files cannot tell them apart. Still, the wrist value (−2 ms) is below even the lower bound (16 ms), so a hardware difference alone does not explain it.

### What I changed and what I did not

- I did not change the audit's computation. There is no evidence that a constant fitted to DROID alone would also hold for SO-100 or ALOHA.
- Instead, I changed how results are reported. (1) As in the first pass, only dataset medians are given, no per-episode values. (2) Each median gets a bootstrap 90% range. (3) Absolute values for fixed cameras carry a ±30 ms systematic error (0.5 frames at 15 fps, 1 frame at 30 fps). (4) Differences between cameras under 40 ms are not reported. (5) The report states that wrist cameras tend to read low.

## Limitations

- The ground truth is itself a range. The ZED time is the USB arrival time, which is later than the actual exposure (buffering of 0 to 4 frames). DROID's 41 ms is an estimated constant. So all I can say about the ground truth is "at least 16 ms, 57 ms by DROID's estimate".
- One hardware setup. Only Franka, ZED 2 and ZED Mini, and 15 Hz VR teleoperation. There is no evidence that SO-100 (30 fps, USB webcams, leader arm) or ALOHA are biased in the same direction and by the same amount.
- Small sample. 49 episodes, 4 per lab.
- Conversion to ms. The audit computes ms from the `info.json` fps, but DROID's real period is 70 ms, so the ms values come out 5% low. The 226 ms command → state lag becomes 240 ms with the real period.
- No ground truth for command → state. The only thing confirmed as ground truth in DROID is the recording order (when the command was sent and when the next state was read). The servo following time is a guess: the audit value minus that share.

## Reproduce

```
cd groundtruth
python pick_eps.py data/picks.json && python fetch.py data/picks.json data
python gt_analyze.py data data/gt_results.json && python gt_agg.py data/gt_results.json
```

I deleted the downloaded raw h5 and MP4 files (about 1.2 GB) and the converted videos and parquet files (about 0.24 GB) after use. The chosen episodes are listed in `report/gt/droid_picks.json`, and the numbers are in `report/gt/*.json` and `droid_gt_agg.txt`.

References: DROID code github.com/droid-dataset/droid · ZED `TIME_REFERENCE` docs stereolabs.com/docs/api_3.X/python/classpyzed_1_1sl_1_1TIME__REFERENCE.html · Stereolabs forum "Understanding Latency" (community.stereolabs.com/t/understanding-latency/3415).
