"""The standard tracking model: what a football adapter must provide, as DuckDB views.

Coordinates are metres with the origin at the centre spot, x along the pitch (goal lines at ±pitch_length/2), y
across it. Tracking coordinates are fixed (teams swap ends at half time; `matches.home_side_<period>` says which way
the home team attacks). Frame numbers are per match; `matches.fps` gives the rate. Adapters convert their provider's
data into this, so geometry, measures and pages never depend on the provider.

Every view can carry extra provider columns after the standard ones (the table page shows them all).
"""
from __future__ import annotations

from pitchside.core.sources import Capability

# view -> (capability that brings it, required columns, optional columns)
VIEWS: dict[str, tuple[Capability, list[str], list[str]]] = {
    "matches": (Capability.TRACKING,
                ["match_id", "date", "home_team_id", "away_team_id", "home_team", "away_team", "pitch_length",
                 "pitch_width", "fps", "home_side_1", "home_side_2"],
                ["home_score", "away_score", "label"]),
    "teams": (Capability.TRACKING, ["team_id", "name", "short_name", "colour"], ["acronym", "number_colour"]),
    "lineups": (Capability.TRACKING,
                ["match_id", "player_id", "team_id", "name", "short_name", "number", "role", "role_group",
                 "start_frame", "end_frame", "is_goalkeeper"], ["role_acronym"]),
    "frames": (Capability.TRACKING,
               ["match_id", "frame", "period", "period_time_s", "ball_x", "ball_y", "is_empty"],
               ["ball_z", "ball_detected", "possession_team_id", "x_top_left", "y_top_left", "x_top_right",
                "y_top_right", "x_bottom_right", "y_bottom_right", "x_bottom_left", "y_bottom_left",
                "phase_id", "phase_in_possession", "phase_out_of_possession", "phase_team_in_possession_id"]),
    "positions": (Capability.TRACKING,
                  ["match_id", "frame", "period", "player_id", "team_id", "x", "y", "detected"],
                  ["x_s", "y_s", "vx", "vy", "speed", "unseen_s", "phase_id", "phase_in_possession",
                   "phase_out_of_possession", "phase_team_in_possession_id"]),
    "events": (Capability.EVENTS,
               ["match_id", "event_id", "frame_start", "frame_end", "period", "type", "subtype", "player_id",
                "team_id", "start_x", "start_y"],
               ["end_x", "end_y", "phase_id", "phase_in_possession", "phase_out_of_possession"]),
    "phases": (Capability.PHASES,
               ["match_id", "phase_id", "frame_start", "frame_end", "period", "team_in_possession_id",
                "in_possession_phase", "out_of_possession_phase"], []),
    "facing": (Capability.FACING, ["match_id", "frame", "player_id", "facing_deg"], []),
    # body pose: frames at the pose rate (their tracking frame, fractional) and joints in pitch metres
    "pose_frames": (Capability.POSE, ["match_id", "frame", "tracking_frame"], []),
    "pose_joints": (Capability.POSE, ["match_id", "frame", "player_id"], []),
}

TRACKING_VIEWS = [v for v, (cap, _, _) in VIEWS.items() if cap == Capability.TRACKING]


def views_for(capabilities) -> list[str]:
    return [v for v, (cap, _, _) in VIEWS.items() if cap in capabilities]
