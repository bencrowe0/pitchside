"""Phase 3 round C: the skeleton panel. Body pose joints read where the source has them (`pose_frames`,
`pose_joints` views over the cleaned files, never copied into the cache), one player at the pose frame nearest a
tracking frame (`football/pose.py`)."""
import numpy as np
import pytest

from pitchside.core.sources import Capability
from pitchside.football import pose as PO

POSE = (1925299, 1996435)


def test_bones_join_known_joints():
    assert len(PO.JOINTS) == 29 and len(set(PO.JOINTS)) == 29
    assert all(a in PO.JOINTS and b in PO.JOINTS and a != b for a, b in PO.BONES)
    # every joint is on the skeleton
    assert {j for b in PO.BONES for j in b} == set(PO.JOINTS)


def test_the_source_offers_pose_on_its_two_matches(cup):
    src, db = cup
    assert Capability.POSE in src.capabilities and set(PO.pose_matches(db)) == set(POSE)
    assert {"pose_frames", "pose_joints"} <= set(src.views())


def test_a_skeleton_stands_where_tracking_has_him(cup):
    """At a frame where a player is seen, his joints are at his tracked spot (the hip within 1.5 m), the pose frame is
    the nearest one (2.5 per tracking frame), and the panel gets every joint."""
    _, db = cup
    mid = POSE[0]
    row = db.df(f"""SELECT p.frame, p.player_id, p.x, p.y FROM positions p
                    JOIN facing f USING (match_id, frame, player_id)
                    WHERE p.match_id = {mid} AND p.detected ORDER BY p.frame LIMIT 1 OFFSET 200000""").iloc[0]
    sk = PO.skeleton(db, mid, int(row.frame), int(row.player_id))
    assert sk is not None and list(sk["joints"].joint) == PO.JOINTS
    assert abs(sk["pose_frame"] - (25 + 2.5 * (int(row.frame) - 10))) <= 0.5     # nearest of 2.5 per frame
    hip = sk["joints"].set_index("joint").loc["midHip"]
    assert np.hypot(hip.x - row.x, hip.y - row.y) < 1.5
    assert 0.5 < sk["joints"].z.max() < 2.3                     # a standing person's height, metres
    assert isinstance(sk["implausible"], bool)
    assert sk["facing_deg"] is None or -180 <= sk["facing_deg"] <= 360


def test_no_skeleton_where_there_is_no_pose(cup):
    src, db = cup
    other = next(m for m in src.match_ids() if m not in POSE)
    assert PO.skeleton(db, other, 20000, 1) is None
    assert PO.skeleton(db, POSE[0], 10**9, 1) is None              # beyond the match: no pose frame near it


def test_the_skeleton_chart_draws_every_bone_it_can(cup):
    from pitchside.app.pitch import skeleton_fig
    _, db = cup
    mid = POSE[1]
    row = db.df(f"""SELECT p.frame, p.player_id FROM positions p JOIN facing f USING (match_id, frame, player_id)
                    WHERE p.match_id = {mid} AND p.detected ORDER BY p.frame LIMIT 1 OFFSET 50000""").iloc[0]
    sk = PO.skeleton(db, mid, int(row.frame), int(row.player_id))
    fig = skeleton_fig(sk["joints"], "#9 Test: body pose", "sub", "#33BBEE")
    j = sk["joints"].set_index("joint")
    drawable = sum(j.loc[[a, b], ["x", "y", "z"]].notna().all().all() for a, b in PO.BONES)
    assert len(fig.data) == 3 and list(fig.data[0].x).count(None) == drawable > 20
    assert len(fig.data[1].x) + len(fig.data[2].x) == len(PO.JOINTS)
    assert abs(fig.data[0].x[0] - (j.loc[PO.BONES[0][0], "x"] - j.loc["midHip", "x"])) < 1e-9   # centred on the hips
