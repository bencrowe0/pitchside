"""Body pose for the skeleton panel under Playback (PLAN.md phase 3, round C): one player's joints at the pose frame
nearest a tracking frame, where the source has pose (`Capability.POSE`: SkillCorner's two pose matches, 29 joints at
25 fps in pitch metres; the views read the cleaned files where they are, ~360 MB a match, never copied).
"""
from __future__ import annotations

import pandas as pd

from pitchside.core.sources import Capability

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
NEAR = 1.0                   # tracking frames: a pose frame further than this from the asked frame isn't "at" it


def pose_matches(db) -> list[int]:
    if Capability.POSE not in db.source.capabilities:
        return []
    return sorted(int(m) for m in db.df("SELECT DISTINCT match_id FROM pose_frames").match_id)


def skeleton(db, mid: int, frame: int, player_id: int) -> dict | None:
    """The player's joints at the pose frame nearest tracking frame `frame`: {pose_frame, joints (joint, x, y, z, err:
    metres, err in cm), implausible (SkillCorner's bone-length check failed), facing_deg (shoulder facing, or None)};
    None when the match has no pose, no pose frame lies within NEAR tracking frames, or he has no joints there."""
    if int(mid) not in pose_matches(db):
        return None
    pf = db.df(f"""SELECT frame FROM pose_frames WHERE match_id = {int(mid)}
                   AND abs(tracking_frame - {int(frame)}) <= {NEAR}
                   ORDER BY abs(tracking_frame - {int(frame)}), frame LIMIT 1""")
    if pf.empty:
        return None
    pfr = int(pf.frame.iloc[0])
    cols = ", ".join(f"{j}_{a}" for j in JOINTS for a in ("x", "y", "z", "err"))
    r = db.df(f"""SELECT {cols}, qc_bone_implausible, facing_deg FROM pose_joints
                  WHERE match_id = {int(mid)} AND frame = {pfr} AND player_id = {int(player_id)}""")
    if r.empty:
        return None
    row = r.iloc[0]
    joints = pd.DataFrame([{"joint": j, "x": row[f"{j}_x"], "y": row[f"{j}_y"], "z": row[f"{j}_z"],
                            "err": row[f"{j}_err"]} for j in JOINTS])
    if joints[["x", "y", "z"]].isna().all().all():
        return None
    return {"pose_frame": pfr, "joints": joints, "implausible": bool(row.qc_bone_implausible),
            "facing_deg": None if pd.isna(row.facing_deg) else float(row.facing_deg)}
