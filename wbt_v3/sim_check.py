#!/usr/bin/env python3
"""Known-answer check: replay recorded G1 motion in a simple textured room, render the three camera
positions with a delay we choose, and run the same estimator. Usage: MUJOCO_GL=egl python sim_check.py --delay 50

The room is easier than real footage: the robot body is not drawn and nothing else moves.
"""
import argparse
import os

import cv2
import mujoco
import numpy as np
import pandas as pd
from huggingface_hub import hf_hub_download

import lag

ap = argparse.ArgumentParser()
ap.add_argument("--delay", type=float, default=0, help="ms")
ap.add_argument("--episodes", type=int, default=2)
ap.add_argument("--frames", type=int, default=400)
ap.add_argument("--task", default="G1_WBT_SMPL_Brainco_Arrange_Meeting_Supplies")
ap.add_argument("--model", default=os.path.join(lag.HERE, "mujoco_menagerie", "unitree_g1", "g1.xml"))
a = ap.parse_args()

spec = mujoco.MjSpec.from_file(a.model)
spec.add_texture(name="chk", type=mujoco.mjtTexture.mjTEXTURE_2D, builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER,
                 rgb1=[.2, .3, .4], rgb2=[.8, .7, .6], width=256, height=256,
                 mark=mujoco.mjtMark.mjMARK_RANDOM, random=.05, markrgb=[0, 0, 0])
mat = spec.add_material(name="chk", texrepeat=[1, 1], texuniform=True)
mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "chk"
world, rng = spec.worldbody, np.random.default_rng(1)


def box(pos, size):
    world.add_geom(type=mujoco.mjtGeom.mjGEOM_BOX, pos=pos, size=size, material="chk", contype=0, conaffinity=0,
                   rgba=[*rng.uniform(.5, 1, 3), 1])


world.add_geom(type=mujoco.mjtGeom.mjGEOM_PLANE, size=[9, 9, .1], material="chk", contype=0, conaffinity=0)
world.add_light(pos=[0, 0, 3.5], dir=[0, 0, -1])
for p, s in (([5, 0, 1.5], [.05, 5, 1.5]), ([-5, 0, 1.5], [.05, 5, 1.5]),
             ([0, 5, 1.5], [5, .05, 1.5]), ([0, -5, 1.5], [5, .05, 1.5])):
    box(p, s)
for _ in range(25):
    x = rng.uniform(-4.5, 4.5, 2)
    if np.hypot(*x) > 1:
        box([*x, rng.uniform(.2, .9)], rng.uniform(.05, .35, 3))


def add_camera(body, name, pos, forward):
    f = np.array(forward, float) / np.linalg.norm(forward)
    x = np.cross(f, [0, 0, 1])
    x /= np.linalg.norm(x)
    spec.body(body).add_camera(name=name, pos=pos, xyaxes=[*x, *np.cross(x, f)], fovy=70)


LINKS = {"head": "torso_link", "wrist_left": "left_wrist_yaw_link", "wrist_right": "right_wrist_yaw_link"}
add_camera(LINKS["head"], "head", [.06, 0, .45], [1, 0, -.9])
add_camera(LINKS["wrist_left"], "wrist_left", [.02, 0, .07], [1, 0, -.5])
add_camera(LINKS["wrist_right"], "wrist_right", [.02, 0, .07], [1, 0, -.5])
for geom in list(spec.geoms):
    if geom.type == mujoco.mjtGeom.mjGEOM_MESH:
        spec.delete(geom)
M = spec.compile()
M.vis.quality.shadowsize = M.vis.quality.offsamples = 0
data, renderer = mujoco.MjData(M), mujoco.Renderer(M, 120, 160)

df = pd.read_parquet(hf_hub_download("unitreerobotics/" + a.task, "data/chunk-000/file-000.parquet", repo_type="dataset"),
                     columns=[lag.STATE, "episode_index", "frame_index"])
out = {k: [] for k in LINKS}
for _, g in list(df.groupby("episode_index"))[:a.episodes]:
    Q = np.stack(g.sort_values("frame_index")[lag.STATE]).astype(float)
    Q = Q[len(Q) // 5:][:a.frames]
    t = np.arange(len(Q)) / lag.FPS
    late = np.clip(t - a.delay / 1000, 0, None)
    shown = np.stack([np.interp(late, t, Q[:, j]) for j in range(Q.shape[1])], 1)
    shown[:, 3:7] /= np.linalg.norm(shown[:, 3:7], axis=1, keepdims=True)
    frames = {k: [] for k in LINKS}
    for q in shown:
        data.qpos[:] = q
        mujoco.mj_forward(M, data)
        for k in LINKS:
            renderer.update_scene(data, k)
            frames[k].append(np.ascontiguousarray(cv2.cvtColor(renderer.render(), cv2.COLOR_RGB2GRAY)))
    motion = lag.link_motion(M, Q)
    for k, link in LINKS.items():
        out[k].append(round(lag.flow_lag(lag.image_motion(frames[k]), motion[link])["lag"] * 1000 / lag.FPS, 1))
print(f"true delay {a.delay:g} ms, estimated:", out)
