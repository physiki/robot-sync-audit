## What was measured

- Population: 91,036 Hugging Face datasets tagged `LeRobot` (list taken 2026-12-29 01:5x KST).
- Selection: not gated; simulation and first-person human video excluded by name, tags and robot_type; `meta/info.json` has action, observation.state and video; format v2.x or v3.0.
  - Top 100 by downloads: ranks 1 to 213 scanned, the 100 that qualified.
  - Random 100: the remaining 84,363 (after name/tag filtering) shuffled with seed 20261229; 118 opened, the 100 that qualified.
  - 5 datasets that turned out to be simulation after the audit (README or robot_type; `lists/excluded_sim.json`: OmniGibson, a BEHAVIOR-1K copy, Isaac Lab, ...) were removed and replaced by the next candidates under the same rules and seed order (top list scanned to rank 216).
  - Lists: `lists/targets.jsonl`, screening log `lists/screen.jsonl`.
- Result: 200 audited, 197 measured to the end (top 99, random 98), 3 failed.
  - Failure reasons (each is a defect in the data itself): video decode error (broken packet) ×1; v3.0 but no meta/episodes files ×1; data parquet referenced by info.json missing (404, lance-format repo) ×1
- Format: v3.0 102, v2.1 80, v2.0 15. fps: 30.0→153, 15.0→12, 10.0→11, 50.0→7, 5.0→6, 20.0→3, 25.0→3, 3.75→1.
- Robot family: SO-100/101 75, Other 21, AI2 Alphabot 15, Franka 14, ALOHA 12, Unitree 9, Leju Kuavo 7, Unknown 6, YAM 5, LeKiwi 4, WidowX 4, Unitree (guessed from name) 3, OpenArm 3, AgiBot 2, Google Robot 2, xArm 2, Agilex Cobot Magic (ALOHA-type) 2, UR (guessed from name) 2, UR 1, Stretch 1, KUKA 1, Sawyer 1, Agilex Cobot Magic (ALOHA-type) (guessed from name) 1, Airbot 1, ALOHA (guessed from name) 1, xArm (guessed from name) 1, Koch 1.
- Sample: v3.0 up to the first 50 episodes of the first data file, v2.x 24 episodes spread over the whole set. Up to 2 cameras (one fixed + one wrist preferred), at most 500 MB of video and 15,000 frames per camera.

## 1. Are timestamps real capture times?

- Of 197 datasets with a timestamp column, **196/197 (99%) are computed as `frame_index / fps`** (difference under 0.5 ms).
- Classes: computed 196, computed (on grid, dropped frames or start offset) 1.
- Not computed:

| Dataset | fps | Class | Share of intervals on grid | dt std ms | Intervals > 1.5/fps |
|---|---|---|---|---|---|
| periphanes/droid_filter_lerobot | 15.0 | computed (on grid, dropped frames or start offset) | 1.0 | 27.013 | 3 |

- Video pts intervals: 364/364 (100%) of 364 measured cameras have constant intervals (std under 0.1 ms). The video times are also stamped from fps at encoding, so they carry no real shutter time.
- Video frames in the episode window != data rows: 8/364 (2%) cameras; cameras with rows that have no frame at their timestamp (+-0.5/fps): 2.

## 2. Command (action) → state (observation.state) lag

- Datasets determined: 101/197 (51%). Each dataset contributes the median over its episodes; the table shows the distribution of those medians.

| Group | Datasets | Median ms | IQR ms | 10-90% ms |
|---|---|---|---|---|
| All | 101 | 107.4 | 94.4 ~ 150.6 | 80.2 ~ 256.5 |
| corr >= 0.5 (reliable) | 83 | 104.9 | 92.6 ~ 120.1 | 80.2 ~ 165.2 |
| corr 0.3-0.5 (weak) | 18 | 302.2 | 173.9 ~ 520.7 | 86.9 ~ 592.6 |
| action is joint | 86 | 105.6 | 93.0 ~ 123.3 | 80.3 ~ 221.5 |
| action is cartesian | 9 | 502.2 | 464.2 ~ 562.8 | 255.6 ~ 592.6 |
| action is mixed | 5 | 125.0 | 2.2 ~ 166.1 | 1.9 ~ 254.2 |

#### By robot family

| Family | Datasets | Median ms | IQR ms | 10-90% ms |
|---|---|---|---|---|
| SO-100/101 | 53 | 106.9 | 100.9 ~ 120.3 | 91.4 ~ 145.0 |
| Other | 10 | 115.7 | 97.0 ~ 144.2 | 88.5 ~ 181.1 |
| Franka | 9 | 464.2 | 226.8 ~ 502.2 | 225.3 ~ 534.1 |
| Unitree | 6 | 110.6 | 84.3 ~ 198.7 | 79.8 ~ 222.0 |
| YAM | 5 | 76.9 | 56.3 ~ 101.3 | 45.1 ~ 110.2 |
| WidowX | 4 | 442.0 | 236.5 ~ 592.6 | 137.8 ~ 592.6 |
| ALOHA | 3 | 80.2 | 78.4 ~ 88.7 | 77.3 ~ 93.8 |
| Unitree (guessed from name) | 2 | 2.0 | 1.8 ~ 2.1 | 1.8 ~ 2.2 |
| OpenArm | 2 | 94.4 | 90.2 ~ 98.5 | 87.8 ~ 100.9 |
| Unknown | 2 | 436.3 | 343.4 ~ 529.2 | 287.6 ~ 585.0 |
| LeKiwi | 1 | 166.1 | 166.1 ~ 166.1 | 166.1 ~ 166.1 |
| Agilex Cobot Magic (ALOHA-type) (guessed from name) | 1 | -30.7 | -30.7 ~ -30.7 | -30.7 ~ -30.7 |
| ALOHA (guessed from name) | 1 | 62.6 | 62.6 ~ 62.6 | 62.6 ~ 62.6 |
| Koch | 1 | 106.7 | 106.7 ~ 106.7 | 106.7 ~ 106.7 |
| UR (guessed from name) | 1 | 256.5 | 256.5 ~ 256.5 | 256.5 ~ 256.5 |

#### By fps (in frames)

| fps | Datasets | Median frames | IQR | 10-90% |
|---|---|---|---|---|
| 5.0 | 4 | 2.21 | 1.4 ~ 2.96 | 1.31 ~ 2.96 |
| 10.0 | 3 | 2.56 | 2.11 ~ 3.6 | 1.84 ~ 4.23 |
| 15.0 | 9 | 7.48 | 3.4 ~ 7.9 | 3.38 ~ 8.62 |
| 20.0 | 2 | 4.68 | 4.6 ~ 4.77 | 4.55 ~ 4.82 |
| 25.0 | 1 | 2.34 | 2.34 ~ 2.34 | 2.34 ~ 2.34 |
| 30.0 | 77 | 3.15 | 2.77 ~ 3.54 | 2.38 ~ 4.29 |
| 50.0 | 5 | 4.01 | 3.83 ~ 4.86 | 3.41 ~ 11.33 |

- Undetermined reasons: state copies action (shifted 0-2 frames) 31, only 1-2 episodes (fewer than 3) 25, suspected copy (integer lag, corr ~1) 11, action is a delta 10, low correlation 7, action/state dims or names do not match 6, episode too short 2, no motion 2, peak at search edge 1, action/state in different spaces (joint vs Cartesian) 1.
- state equals action in over 90% of rows (a copy): 8: ConnorJiang/qg_act_rm75_to_seal, RoboCOIN/Agilex_Cobot_Magic_fold_towel_brown, RoboCOIN/Agilex_Cobot_Magic_place_towel_flat, RoboCOIN/Agilex_Cobot_Magic_storage_towel, RoboCOIN/Agilex_Cobot_Magic_sweep_coffee_beans, RoboCOIN/Airbot_MMK2_organize_plate, andnetdeboer/Move_The_Pepsi_Box_gripper_measured_lead6_inpainted, brandonyang/umi-live-dataset
- state equals the action from one frame earlier: 20: GT-111/agibotworld_alpha_v3_eef, RoboCOIN/AI2_Alphabot_2_arrange_teaset, RoboCOIN/AI2_Alphabot_2_clink_glasses, RoboCOIN/AI2_Alphabot_2_heat_test_tube, RoboCOIN/AI2_Alphabot_2_insert_hose_into_hole, RoboCOIN/AI2_Alphabot_2_insert_straw, RoboCOIN/AI2_Alphabot_2_insert_water_pipe, RoboCOIN/AI2_Alphabot_2_organize_cosmetics, RoboCOIN/AI2_Alphabot_2_package_fruit, RoboCOIN/AI2_Alphabot_2_pick_stirring_rod, RoboCOIN/AI2_Alphabot_2_place_pen, RoboCOIN/AI2_Alphabot_2_sort_garbage_bag_and_box
- Over 200 ms: lerobot/droid_100 622.2ms(Unknown), Qu3tzal/bridgev2 592.6ms(WidowX), jesbu1/bridge_v2_lerobot 592.6ms(WidowX), cadene/droid 562.8ms(Franka), saaduddinM/rbo_oxe_base_droid_lerobot 526.9ms(Franka), periphanes/droid_filter_lerobot 502.2ms(Franka), IPEC-COMMUNITY/droid_lerobot 498.7ms(Franka), IPEC-COMMUNITY/furniture_bench_dataset_lerobot 464.2ms(Franka), CarolinePascal/grabette-april-tag-0 313.0ms(Other), IPEC-COMMUNITY/bridge_orig_lerobot 291.3ms(WidowX)
- 0 ms or less (state ahead of command): RoboCOIN/Agilex_Cobot_Magic_pick_duck_0 -30.7ms

## 3. Video → state offset

- Of 364 measured cameras: 260 determined, 0 skipped ().
- Positive = video lags state. One value per camera: the median over episodes.

| Group | Cameras | Median ms | IQR ms | 10-90% ms |
|---|---|---|---|---|
| All | 260 | 43.3 | 5.8 ~ 68.4 | -14.8 ~ 107.0 |
| Fixed cameras | 157 | 45.6 | 18.2 ~ 74.5 | -2.6 ~ 108.8 |
| Wrist cameras | 103 | 35.7 | 0.8 ~ 60.2 | -21.7 ~ 90.5 |
| Codec h264 | 71 | 51.2 | 20.2 ~ 69.2 | 1.5 ~ 110.0 |
| Codec libdav1d | 189 | 38.0 | 1.7 ~ 68.2 | -22.1 ~ 106.0 |

#### By robot family

| Family | Cameras | Median ms | IQR ms | 10-90% ms |
|---|---|---|---|---|
| SO-100/101 | 95 | 51.2 | 35.2 ~ 68.6 | 7.8 ~ 105.5 |
| Other | 23 | 45.4 | 20.4 ~ 75.6 | -15.4 ~ 130.1 |
| AI2 Alphabot | 23 | -22.7 | -41.4 ~ -6.6 | -58.7 ~ 36.3 |
| Franka | 22 | 5.9 | 0.2 ~ 42.0 | -3.2 ~ 109.8 |
| ALOHA | 19 | 12.9 | 3.6 ~ 49.8 | 1.6 ~ 80.1 |
| Unitree | 13 | 71.9 | 51.8 ~ 99.7 | 45.2 ~ 135.6 |
| Leju Kuavo | 13 | 60.4 | 45.4 ~ 66.8 | 40.2 ~ 90.4 |
| YAM | 10 | 6.2 | -46.8 ~ 21.6 | -56.9 ~ 22.9 |
| WidowX | 7 | 52.6 | 37.0 ~ 69.0 | 20.6 ~ 81.7 |
| Agilex Cobot Magic (ALOHA-type) | 4 | 13.2 | -2.4 ~ 27.5 | -5.6 ~ 28.5 |
| Unitree (guessed from name) | 4 | 65.8 | 0.1 ~ 132.6 | -0.4 ~ 135.3 |
| UR (guessed from name) | 4 | 69.0 | 46.3 ~ 90.9 | 41.9 ~ 93.8 |
| Unknown | 4 | 244.5 | 24.5 ~ 457.7 | 9.7 ~ 460.3 |
| OpenArm | 3 | 58.8 | 48.0 ~ 72.4 | 41.5 ~ 80.6 |
| LeKiwi | 2 | 4.5 | 3.4 ~ 5.6 | 2.7 ~ 6.3 |
| AgiBot | 2 | 10.7 | 4.8 ~ 16.6 | 1.3 ~ 20.1 |
| Google Robot | 2 | 55.6 | 27.5 ~ 83.6 | 10.7 ~ 100.4 |
| UR | 2 | 89.1 | 88.0 ~ 90.1 | 87.3 ~ 90.8 |
| Agilex Cobot Magic (ALOHA-type) (guessed from name) | 2 | 4.0 | 2.6 ~ 5.3 | 1.8 ~ 6.2 |
| ALOHA (guessed from name) | 2 | 8.2 | -41.6 ~ 58.1 | -71.6 ~ 88.1 |
| Koch | 2 | 41.2 | 27.2 ~ 55.2 | 18.8 ~ 63.6 |
| Stretch | 1 | -7.1 | -7.1 ~ -7.1 | -7.1 ~ -7.1 |
| Airbot | 1 | 272.0 | 272.0 ~ 272.0 | 272.0 ~ 272.0 |

- |offset| > 0.5 frame: 190/260 (73%), > 1 frame: 153/260 (59%), > 2 frames: 70/260 (27%). > 50 ms: 118/260 (45%), > 100 ms: 33/260 (13%).
- Determined: fixed cameras 157/235 (67%), wrist cameras 103/129 (80%).
- Undetermined reasons: only 1-2 episodes (fewer than 3) 50, low correlation 45, episode too short / too few video frames 4, peak at search edge 3, no video change 1, no motion 1.
- Offset difference between two cameras of the same dataset: median 23.6 ms, 90% 64.5 ms, max 345.9 ms (n=113).

#### Cameras with the largest offset

| Dataset | Camera | ms | Frames | Corr | Kind |
|---|---|---|---|---|---|
| lerobot/stanford_robocook | image_1 | 462.1 | 2.311 | 0.48 | fixed |
| lerobot/stanford_robocook | image_2 | 456.2 | 2.281 | 0.706 | fixed |
| BitRobot/berkeley-frodobots-lerobot-7k | front | 329.7 | 3.297 | 0.421 | fixed |
| IPEC-COMMUNITY/taco_play_lerobot | rgb_static | 328.6 | 4.929 | 0.523 | fixed |
| RoboCOIN/AI2_Alphabot_2_stamp_document | cam_front_chest_rgb | 305.2 | 9.155 | 0.57 | fixed |
| RoboCOIN/Airbot_MMK2_organize_plate | cam_left_wrist_rgb | 272.0 | 8.159 | 0.544 | wrist |
| zekaiwang/trex_dataset | head_left | -208.2 | -6.247 | 0.604 | fixed |
| RoboCOIN/Galbot_G1_fold_clothes_1 | cam_left_wrist_rgb | 197.1 | 5.914 | 0.481 | wrist |
| RoboCOIN/AI2_Alphabot_2_stamp_document | cam_left_wrist_rgb | 186.5 | 5.595 | 0.684 | wrist |
| Yeshun-weston/eval_so101_50ep_3m | front | 149.9 | 4.498 | 0.548 | fixed |
| Hailey-5-2026/test3_20ep_20260910_112445 | front | -146.7 | -4.401 | 0.547 | fixed |
| CarolinePascal/grabette-april-tag-0 | right_cam0 | 142.8 | 7.139 | 0.467 | fixed |

## 4. Anomaly signals

- Datasets with at least one flag: 125/197 (63%).

| Flag | Datasets | Examples |
|---|---|---|
| repeated video frames while moving | 61/197 (31%) | 08semi/tika1, AlexanderBravoWeber/Put_marker_in_box_20261005_123442, AnonymousMouse404/Red_domino2_20260629_140019, AutoRLBench/armnet_c01n-rlt5k-20261122_train_92 |
| one-frame state spikes | 20/197 (10%) | BitRobot/HIW-500-LeRobot, BitRobot/berkeley-frodobots-lerobot-7k, LennartMnd/first_record, RoboCOIN/AI2_Alphabot_2_pick_stirring_rod |
| state copies action 1-2 frames earlier | 20/197 (10%) | GT-111/agibotworld_alpha_v3_eef, RoboCOIN/AI2_Alphabot_2_arrange_teaset, RoboCOIN/AI2_Alphabot_2_clink_glasses, RoboCOIN/AI2_Alphabot_2_heat_test_tube |
| state dims never move | 15/197 (8%) | 08semi/tika1, ConnorJiang/qg_act_rm75_to_seal, GT-111/agibotworld_alpha_v3_eef, IPEC-COMMUNITY/language_table_lerobot |
| state frozen while commanded | 14/197 (7%) | AutoRLBench/armnet_c01n-rlt5k-20261122_train_92, AutoRLBench/armnet_c03-dsrl-20261119b_train_200, CarolinePascal/grabette-april-tag-0, Jasonstephane/diffusion_of_scissor_to_test_the_cube10 |
| state copies action | 12/197 (6%) | ConnorJiang/qg_act_rm75_to_seal, RoboCOIN/Agilex_Cobot_Magic_fold_towel_brown, RoboCOIN/Agilex_Cobot_Magic_heat_burger, RoboCOIN/Agilex_Cobot_Magic_heat_sandwich |
| episode stats mismatch | 7/197 (4%) | RoboCOIN/Agilex_Cobot_Magic_fold_towel_brown, RoboCOIN/Agilex_Cobot_Magic_heat_burger, RoboCOIN/Agilex_Cobot_Magic_heat_sandwich, RoboCOIN/Agilex_Cobot_Magic_make_sandwiche |
| black frames | 5/197 (3%) | IPEC-COMMUNITY/bridge_orig_lerobot, Qu3tzal/bridgev2, adityx23/Pi-Atlas-Full, jesbu1/bridge_v2_lerobot |
| video frames != data rows | 4/197 (2%) | alicheraghi/robot-arm, andnetdeboer/Move_The_Pepsi_Box_gripper_measured_lead6_inpainted, luckyrobots/so100_pickandplace_teleop, periphanes/droid_filter_lerobot |
| quaternion sign flips | 2/197 (1%) | IPEC-COMMUNITY/fractal20220817_data_lerobot, IPEC-COMMUNITY/furniture_bench_dataset_lerobot |
| rows without a video frame | 1/197 (1%) | periphanes/droid_filter_lerobot |
| dropped timestamps | 1/197 (1%) | periphanes/droid_filter_lerobot |

- Share of rows where the state equals the previous frame (per dataset): median 0.067, 90% 0.466. Over 30%: 15: IPEC-COMMUNITY/roboturk_lerobot 1.0, sakufff/so100_test_2 0.8862, Waffle0829/lekiwi_spin_cycle 0.741, naosu00roboma/so101_pick_place 0.7356, brandonyang/robot-umi-lidar3d-e2e 0.6715, RoboCOIN/Agilex_Cobot_Magic_storage_towel 0.6382, CelerySticks/TracingCurvedTouchingDatatest_20260825_180507 0.6346, RoboCOIN/Agilex_Cobot_Magic_fold_towel_brown 0.601


- Share of repeated video frames while moving (per camera): over 2% 83/363 (23%), over 10% 37/363 (10%).

| Dataset | Camera | Repeated while moving | Repeated overall | Black frames |
|---|---|---|---|---|
| IPEC-COMMUNITY/bridge_orig_lerobot | image_3 | 76.8% | 74.7% | 688 |
| IPEC-COMMUNITY/bridge_orig_lerobot | image_2 | 45.3% | 44.0% | 405 |
| Qu3tzal/bridgev2 | image_1 | 45.3% | 44.1% | 427 |
| jesbu1/bridge_v2_lerobot | image_1 | 45.3% | 44.1% | 427 |
| naavox/move_clutter_combined_384_2 | overhead_camera | 42.9% | 43.2% | 0 |
| salmonHan/record-test_20260528_012035 | front | 32.1% | 33.3% | 0 |
| Qipei/Task_woodjoint_connect_sheet_10 | cam_high | 30.9% | 33.4% | 0 |
| Qipei/Task_data_scaling03_06 | cam_high | 30.6% | 29.6% | 0 |
| Qipei/Task_data_scaling03_06 | cam_left_wrist | 29.5% | 29.8% | 0 |
| Qipei/Task_woodjoint_connect_sheet_10 | cam_left_wrist | 28.5% | 29.3% | 0 |
| robot-learning-group47/eval_try_step7000_red | camera1 | 26.7% | 28.9% | 0 |
| Jasonstephane/diffusion_of_scissor_to_test_the_cube10 | tuy | 26.2% | 30.4% | 0 |

#### State spikes and quaternion flips (most spikes first)

| Dataset | Spikes | Quaternion flips | Dims with most spikes | Example (before, spike, after; working range) |
|---|---|---|---|---|
| IPEC-COMMUNITY/furniture_bench_dataset_lerobot | 0 | 261 |  |  |
| IPEC-COMMUNITY/fractal20220817_data_lerobot | 0 | 20 |  |  |
| robot-lev/reassemble | 564 | 0 | 14 486, 19 46, 18 18 | 14: [-0.771, 0.3002, -0.8702] (range 4.9393) |
| RoboCOIN/Galbot_G1_bag_table_trash_1 | 414 | 0 | base_vel_angular_z_rad_s 136, base_vel_x_m_s 127, base_vel_y_m_s 126 | base_vel_angular_z_rad_s: [0.0053, 0.0187, 0.0045] (range 0.05) |
| RoboCOIN/Leju_Kuavo_4_sensor_card_swiping_13 | 104 | 0 | head_joint_2_rad 102, left_leg_joint_4_rad 1, right_leg_joint_5_rad 1 | head_joint_2_rad: [-0.0011, -0.0008, -0.0011] (range 0.0019) |
| BitRobot/HIW-500-LeRobot | 89 | 0 | kLeftAnkleRoll.q 35, kRightAnkleRoll.q 28, kRightHipYaw.q 22 | kLeftAnkleRoll.q: [0.118, 0.1732, 0.124] (range 0.2247) |
| lerobot/xarm_push_medium | 46 | 0 | motor_3 45, motor_1 1 | motor_3: [0.8514, 0.8384, 0.849] (range 0.0245) |
| BitRobot/berkeley-frodobots-lerobot-7k | 41 | 0 | accelerometer_x 16, wheel_rpm_2 8, wheel_rpm_0 6 | accelerometer_x: [0.7082, -0.3104, 0.816] (range 2.655) |
| RoboCOIN/Galbot_G1_line_trash_can | 29 | 0 | torso_joint_5_rad 24, torso_joint_4_rad 5 | torso_joint_5_rad: [0.0003, 0.0017, 0.0002] (range 0.001) |
| rbtrprjkt/L-shape-tracing | 21 | 0 | left_carriage_joint.eff 6, joint_2.eff 5, joint_5.eff 5 | left_carriage_joint.eff: [-69.5389, -183.0339, -50.4681] (range 96.2847) |
| RoboCOIN/Galbot_G1_load_floor_trash_3 | 20 | 0 | torso_joint_5_rad 20 | torso_joint_5_rad: [0.0006, -0.0001, 0.0005] (range 0.0017) |
| RoboCOIN/Leju_Kuavo_4_moving_parts_2 | 13 | 0 | right_leg_joint_1_rad 8, left_leg_joint_1_rad 1, left_leg_joint_5_rad 1 | right_leg_joint_1_rad: [-0.0644, -0.0786, -0.0657] (range 0.0646) |
| RoboCOIN/Leju_Kuavo_4_moving_parts_3 | 5 | 0 | right_leg_joint_1_rad 3, right_leg_joint_4_rad 1, head_joint_2_rad 1 | right_leg_joint_1_rad: [0.0001, 0.0136, -0.0009] (range 0.0617) |
| RoboCOIN/Leju_Kuavo_4_sensor_card_swiping_12 | 5 | 0 | left_hand_joint_1_rad 1, left_hand_joint_3_rad 1, left_hand_joint_4_rad 1 | left_hand_joint_1_rad: [1.6406, 0.9774, 1.5184] (range 1.7453) |
| RoboCOIN/Leju_Kuavo_4_sensor_card_swiping_15 | 5 | 0 | left_leg_joint_5_rad 2, left_leg_joint_6_rad 1, right_leg_joint_5_rad 1 | left_leg_joint_5_rad: [-0.4602, -0.3736, -0.4436] (range 0.104) |

## 4-1. Conversions of the same source (DROID, Bridge)

| Dataset | Format | fps | action names (first few) | Command → state | Corr | Video offset ms |
|---|---|---|---|---|---|---|
| IPEC-COMMUNITY/bridge_orig_lerobot | v2.0 | 5.0 | x, y, z, roll, pitch, yaw, gripper | 291.3 ms | 0.479 | image_3 undetermined, image_2 80.5 |
| IPEC-COMMUNITY/droid_lerobot | v2.0 | 15.0 | x, y, z, roll, pitch, yaw, gripper | 498.7 ms | 0.419 | exterior_image_1_left 27.1, wrist_image_left 1.2 |
| Qu3tzal/bridgev2 | v2.1 | 5.0 | x, y, z, roll, pitch, yaw, gripper | 592.6 ms | 0.422 | image_0 52.6, image_1 23.2 |
| allenai/MolmoAct2-DROID-Dataset | v3.0 | 15.0 | joint_0, joint_1, joint_2, joint_3, joint_4, joint_5, joint_6 | 221.4 ms | 0.868 | exterior_1_left 1.7, wrist_left -2.2 |
| cadene/droid | v2.1 | 15.0 | x, y, z, roll, pitch, yaw, gripper | 562.8 ms | 0.411 | exterior_image_2_left 47.0, wrist_image_left 5.9 |
| cadene/droid_1.0.1 | v2.1 | 15.0 | joint_0, joint_1, joint_2, joint_3, joint_4, joint_5, joint_6 | 229.1 ms | 0.907 | exterior_1_left 25.0, wrist_left -14.6 |
| cadene/droid_1.0.1_v30 | v3.0 | 15.0 | joint_0, joint_1, joint_2, joint_3, joint_4, joint_5, joint_6 | 226.3 ms | 0.898 | exterior_1_left 18.3, wrist_left -4.3 |
| jesbu1/bridge_v2_lerobot | v2.0 | 5.0 | x, y, z, roll, pitch, yaw, gripper | 592.6 ms | 0.422 | image_0 50.8, image_1 16.8 |
| lerobot/droid_1.0.1 | v3.0 | 15.0 | joint_0, joint_1, joint_2, joint_3, joint_4, joint_5, joint_6 | 226.8 ms | 0.896 | exterior_1_left 16.4, wrist_left -3.2 |
| lerobot/droid_100 | v3.0 | 15.0 | motor_0, motor_1, motor_2, motor_3, motor_4, motor_5, motor_6 | 622.2 ms | 0.334 | exterior_image_1_left 32.8, wrist_image_left -0.2 |
| periphanes/droid_filter_lerobot | v2.1 | 15.0 | x, y, z, roll, pitch, yaw, gripper | 502.2 ms | 0.378 | secondary 65.2, wrist 0.4 |
| saaduddinM/rbo_oxe_base_droid_lerobot | v2.0 | 15.0 | x, y, z, roll, pitch, yaw, gripper | 526.9 ms | 0.389 | image 0.2 |

## 5. Units, coordinate frames and calibration in the metadata

| Item | Share |
|---|---|
| Units in action/state names (rad, deg, m, ...) | 42/197 (21%) |
| Units mentioned in README | 48/197 (24%) |
| Either | 49/197 (25%) |
| Coordinate frame in names (base, world, tcp, ...) | 1/197 (1%) |
| Coordinate frame mentioned in README | 44/197 (22%) |
| Either | 45/197 (23%) |
| Calibration file or mention | 5/197 (3%) |
| Of those, calibration files in the repo | 2/197 (1%) |
| README is only the LeRobot template | 136/197 (69%) |

- License: apache-2.0 181, mit 8, cc-by-4.0 5, none 2, cc-by-nc-sa-4.0 1.

## 6. Top 100 vs random 100

| | Measured | Computed timestamps | Command → state determined | Command → state median ms | Anomaly flags | Units labelled | Calibration labelled |
|---|---|---|---|---|---|---|---|
| Top | 99 | 98/99 (99%) | 41/99 (41%) | 116.1 | 72/99 (73%) | 49/99 (49%) | 4/99 (4%) |
| Random | 98 | 98/98 (100%) | 60/98 (61%) | 107.0 | 53/98 (54%) | 0/98 (0%) | 1/98 (1%) |

## 7. Validation: inject a known delay and recover it

The state (command → state) or the video motion energy (video → state) was shifted by -5, -3, -1, -0.5, +0.5, +1, +1.5, +2.5, +3, +5 frames (fractional shifts with a cubic spline), and I checked that the estimate moves by the same amount. Error = (estimate after shift - original estimate) - injected delay.

| Dataset | Target | Episodes | Mean abs error (frames) | ms | 95% | Max | Within 0.25 frame | Max error at dataset-median level |
|---|---|---|---|---|---|---|---|---|
| lerobot/svla_so101_pickplace (30.0fps) | command → state | 50 | 0.024 | 0.79 | 0.089 | 0.128 | 100% | 0.06 frames (2.01 ms) |
| lerobot/svla_so101_pickplace (30.0fps) | video up (fixed) | 50 | 0.074 | 2.47 | 0.188 | 0.329 | 99% | 0.084 frames (2.82 ms) |
| lerobot/svla_so101_pickplace (30.0fps) | video side (fixed) | 50 | 0.051 | 1.7 | 0.173 | 0.327 | 99% | 0.059 frames (1.96 ms) |
| lerobot/aloha_static_coffee (50.0fps) | command → state | 50 | 0.045 | 0.9 | 0.177 | 0.4 | 98% | 0.039 frames (0.79 ms) |
| lerobot/aloha_static_coffee (50.0fps) | video cam_high (fixed) | 13 | 0.045 | 0.9 | 0.191 | 0.391 | 98% | 0.052 frames (1.03 ms) |
| lerobot/aloha_static_coffee (50.0fps) | video cam_left_wrist (wrist) | 13 | 0.079 | 1.58 | 0.296 | 1.453 | 91% | 0.254 frames (5.08 ms) |
| campa-rabb/so100_50ep (30.0fps) | command → state | 24 | 0.007 | 0.22 | 0.023 | 0.417 | 100% | 0.002 frames (0.05 ms) |
| campa-rabb/so100_50ep (30.0fps) | video laptop (fixed) | 8 | 0.061 | 2.02 | 0.392 | 0.781 | 90% | 0.011 frames (0.36 ms) |
| campa-rabb/so100_50ep (30.0fps) | video phone (fixed) | 8 | 0.04 | 1.35 | 0.181 | 0.881 | 98% | 0.007 frames (0.24 ms) |
| RoboCOIN/Agilex_Cobot_Magic_storage_towel (30.0fps) | command → state | 24 | 0.0 | 0.0 | 0.0 | 0.0 | 100% | 0.0 frames (0.0 ms) |
| RoboCOIN/Agilex_Cobot_Magic_storage_towel (30.0fps) | video cam_head_rgb (fixed) | 20 | 0.701 | 23.37 | 0.27 | 22.854 | 94% | 0.079 frames (2.64 ms) |
| RoboCOIN/Agilex_Cobot_Magic_storage_towel (30.0fps) | video cam_right_wrist_rgb (wrist) | 24 | 0.085 | 2.82 | 0.134 | 4.13 | 98% | 0.043 frames (1.43 ms) |

