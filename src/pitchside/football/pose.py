"""Body pose for the skeleton panel beside Playback's pitch (PLAN.md phase 3, round C): the clicked player's joints,
streamed with the positions by chunk so the panel moves with playback (Ben, 18 Nov: "the skeleton doesn't move when i
click play"). Where the source has pose (`Capability.POSE`: SkillCorner's two pose matches, 29 joints at 25 fps in
pitch metres; the views read the cleaned files where they are, ~360 MB a match, never copied).

A chunk carries the pose frames that fall on whole tracking frames (25 fps against 10: every other tracking frame,
5 a second); the player interpolates between them. Each frame is one string: per joint x and y relative to his hips
and z above the ground, two base-64 characters each in centimetres offset by 2048 (so ±20.47 m: z too, as feet can
read a centimetre or two below the ground), "__" unknown.
"""
from __future__ import annotations

import functools
import json

import numpy as np

from pitchside.core.sources import Capability

from .facing import B64, UNKNOWN

JOINTS = ["nose", "neck", "lEye", "rEye", "lEar", "rEar", "lShoulder", "rShoulder", "lElbow", "rElbow", "lWrist",
          "rWrist", "lThumb", "rThumb", "lPinky", "rPinky", "midHip", "lHip", "rHip", "lKnee", "rKnee", "lAnkle",
          "rAnkle", "lHeel", "rHeel", "lBigToe", "rBigToe", "lSmallToe", "rSmallToe"]
# The skeleton drawn: head, arms and hands, trunk, legs and feet (the joints SkillCorner's pose names, in pairs).
BONES = [("nose", "lEye"), ("nose", "rEye"), ("lEye", "lEar"), ("rEye", "rEar"), ("nose", "neck"),
         ("neck", "lShoulder"), ("neck", "rShoulder"), ("lShoulder", "lElbow"), ("rShoulder", "rElbow"),
         ("lElbow", "lWrist"), ("rElbow", "rWrist"), ("lWrist", "lThumb"), ("rWrist", "rThumb"),
         ("lWrist", "lPinky"), ("rWrist", "rPinky"), ("neck", "midHip"), ("midHip", "lHip"), ("midHip", "rHip"),
         ("lHip", "lKnee"), ("rHip", "rKnee"), ("lKnee", "lAnkle"), ("rKnee", "rAnkle"), ("lAnkle", "lHeel"),
         ("rAnkle", "rHeel"), ("lAnkle", "lBigToe"), ("rAnkle", "rBigToe"), ("lBigToe", "lSmallToe"),
         ("rBigToe", "rSmallToe")]
OFFSET = 2048                # cm added to every coordinate before encoding (so ±20.47 m)


def pose_matches(db) -> frozenset:
    if Capability.POSE not in db.source.capabilities:
        return frozenset()
    return frozenset(int(m) for m in db.df("SELECT DISTINCT match_id FROM pose_frames").match_id)


def _code(cm: float) -> str:
    v = int(round(cm))
    if not 0 <= v < 4095:
        return UNKNOWN
    return B64[v // 64] + B64[v % 64]


def encode_frame(x, y, z) -> str | None:
    """One pose frame: 29 joints' (x, y, z) in metres as 174 characters (x, y relative to midHip); None without hips."""
    x, y, z = (np.asarray(v, float) for v in (x, y, z))
    h = JOINTS.index("midHip")
    if not (np.isfinite(x[h]) and np.isfinite(y[h])):
        return None
    out = []
    for a, b, c in zip(x - x[h], y - y[h], z):
        for v in (a, b, c):
            out.append(_code(v * 100 + OFFSET) if np.isfinite(v) else UNKNOWN)
    return "".join(out)


def decode_frame(s: str) -> np.ndarray:
    """`encode_frame` undone: an array (29, 3) of metres (x, y relative to the hips), NaN unknown."""
    vals = [np.nan if s[i:i + 2] == UNKNOWN else B64.index(s[i]) * 64 + B64.index(s[i + 1])
            for i in range(0, len(s), 2)]
    return (np.array(vals, float).reshape(len(JOINTS), 3) - OFFSET) / 100


@functools.lru_cache(maxsize=64)
def track(db, mid: int, f0: int, f1: int, player_id: int) -> str:
    """The player's pose for tracking frames f0-f1 as a JSON string {f0, n, rows}: a row per tracking frame, the
    encoded pose where a pose frame falls on it, else null. Cached: chunks are immutable."""
    cols = ", ".join(f"pj.{j}_{a}" for j in JOINTS for a in ("x", "y", "z"))
    d = db.df(f"""SELECT pf.tracking_frame AS f, {cols} FROM pose_joints pj
                  JOIN pose_frames pf ON pf.match_id = pj.match_id AND pf.frame = pj.frame
                  WHERE pj.match_id = {int(mid)} AND pj.player_id = {int(player_id)}
                  AND pf.tracking_frame BETWEEN {int(f0)} AND {int(f1)}
                  AND pf.tracking_frame = round(pf.tracking_frame)""")
    rows: list = [None] * (f1 - f0 + 1)
    for r in d.itertuples(index=False):
        v = np.array(r[1:], float).reshape(len(JOINTS), 3)
        rows[int(r.f) - f0] = encode_frame(v[:, 0], v[:, 1], v[:, 2])
    return json.dumps({"f0": int(f0), "n": int(f1 - f0 + 1), "rows": rows}, separators=(",", ":"))


def default_player(db, mid: int, frame: int, within: int = 600) -> int | None:
    """Whose pose the panel shows before any click (Ben, 18 Nov: "have the body pose panel open by default"): the seen
    player nearest the ball at `frame`, else at the first frame within `within` frames after it that has both (a
    broadcast cut or a replay at the frame); None on a match without pose or when none is found."""
    if int(mid) not in pose_matches(db):
        return None
    d = db.df(f"""SELECT p.player_id FROM positions p JOIN frames f USING (match_id, frame)
                  WHERE p.match_id = {int(mid)} AND p.frame BETWEEN {int(frame)} AND {int(frame) + int(within)}
                  AND p.detected AND f.ball_x IS NOT NULL
                  ORDER BY p.frame, (p.x - f.ball_x) * (p.x - f.ball_x) + (p.y - f.ball_y) * (p.y - f.ball_y),
                           p.player_id
                  LIMIT 1""")
    return None if d.empty else int(d.player_id.iloc[0])


def chunks(db, mid: int, ranges, player_id: int | None, auto: bool = False) -> dict | None:
    """The payload's `pose`: {player (id), chunks [{k, data}]} for `ranges` [(k, first frame, last frame)];
    {player: None, chunks: []} on a pose match with nobody to show (the panel says to click one); None when the
    match has no pose. `auto`: the player wasn't clicked but picked by `default_player` (the panel says so)."""
    if int(mid) not in pose_matches(db):
        return None
    if player_id is None:
        return {"player": None, "chunks": []}
    return {"player": int(player_id), "auto": bool(auto),
            "chunks": [{"k": int(k), "data": track(db, int(mid), int(f0), int(f1), int(player_id))}
                       for k, f0, f1 in ranges]}
