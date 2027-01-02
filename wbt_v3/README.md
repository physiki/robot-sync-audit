# Camera lag in Unitree's UnifoLM-WBT-Dataset V3.0

UnifoLM-WBT-Dataset V3.0 is 307 hours of whole-body teleoperation on a Unitree G1, one LeRobot v3.0 repository per task ([collection](https://huggingface.co/collections/unitreerobotics/unifolm-wbt-dataset-v30-6b1a144e15b8dddf45816f8b)). I measured how far each camera image trails the robot state stored in the same row.

![Image lag per task and camera position](fig_wbt_lag.png)

Measured 2027-01-02 on 210 of 213 tasks, 618 camera positions (head, left wrist, right wrist). The image is late in all of them, with a median of 75 ms. One frame is 33 ms.

| End effector | Tasks | Head camera, median (range) | Wrist cameras, median (range) |
|---|---|---|---|
| Dex1 gripper | 12 | 177 ms (166 to 186) | 69 ms (53 to 115) |
| BrainCo hand | 123 | 68 or 106 ms (59 to 136) | 49 or 85 ms (17 to 122) |
| Inspire hand | 75 | 67 or 111 ms (60 to 138) | 46 or 85 ms (23 to 112) |

Two values mean two groups: BrainCo and Inspire tasks split by head lag below or above 85 ms.

- In all 12 Dex1 tasks the head camera is 93 to 133 ms out of step with the wrist camera furthest from it, so no single shift lines up a whole row.
- The other 198 tasks fall into two groups, with the head camera about 68 ms late in 96 tasks and about 108 ms late in 102. I don't know the cause.
- The left and right head cameras agree within 1 ms.
- I measured the end of 28 tasks as well. In most, the head lag was close to the start (median difference 6.1 ms). In 3 it had moved by more than 20 ms (24, 38 and 44 ms).
- `timestamp` equals `frame_index / 30` in every task I read, so none of this shows in the metadata.
- The wrist joints follow `action.robot_wrist_ref` by 190 to 257 ms (task medians).

Files: `lag_by_task.csv` (one row per task), `lag_start_vs_end.csv`, `lag_by_episode.csv`, raw output in `results/`.

## Correcting for it

Shift each camera by its own lag. For a row at time `t`, use the head image from `t + head_lag` and the wrist images from `t + wrist_lag`. With LeRobot this is `delta_timestamps`, for example `{"observation.images.head_stereo_left": [5 / 30]}` for a Dex1 task. Look at both ends of a task before using one value for all of it, since the lag jumps in a few. I have not tested what this does to a trained policy.

## Method

The recorded state holds the root pose and 29 joints. With the G1 model from MuJoCo Menagerie that gives the motion of the link each camera sits on (torso or wrist), frame by frame. I regress the optical flow of the video, averaged over a 4x3 grid, on that motion at delays from -15 to +15 frames. The delay that explains the most flow is the lag for that episode. A task's number is the median over up to 8 episodes from the first video file, at most 1,000 frames each.

The main audit in this repository uses frame differences and joint speed. On a robot that walks, that method misreads wrist cameras: in the simulated check below it was roughly 25 to 75 ms off. Treat wrist numbers for humanoids in the 197-dataset table with the same caution.

## How far to trust it

On video rendered from recorded G1 motion with a known delay of 0 or 50 ms, the estimate was within 3 ms for all three camera positions (`sim_check.py`). The rendered room is easier than real footage, and I have no hardware timestamps for this dataset.

I also gave the pelvis and the joints separate delays on two tasks, to see whether the state itself is skewed. They mostly agreed within about 12 ms. I would not read anything into head-to-wrist gaps under about 30 ms; the Dex1 gap is three times that.

The lag is relative to the recorded state. If the state was logged late too, the true camera delay is larger. Apart from the 28 tasks above, only the first episodes of each task were measured.

## Run it

```bash
pip install -r ../requirements.txt mujoco opencv-python-headless
git clone --depth 1 https://github.com/google-deepmind/mujoco_menagerie
python lag.py G1_WBT_SMPL_Dex1_Pick_Up_Bread      # about a minute, downloads about 1 GB, deletes it afterwards
python make_tables.py
MUJOCO_GL=egl python sim_check.py --delay 50
```

## Credits

Thanks to Unitree for releasing this much data under Apache-2.0, in a format anyone can check. [RoboAudit](https://github.com/parkjb0826/roboaudit) pointed out computed timestamps in other LeRobot datasets first. The code was written with an AI coding agent.

If you recorded with this rig and know the real camera latency, please open an issue.
