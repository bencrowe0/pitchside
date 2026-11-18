"""The formations block, shared by the team report (any matches) and the match report (one match).

Every shape here is read the same way: a match's ten roles at their average spots over all of its time in a phase
(or with the ball in a third), matched to formation templates (football/formation_detect.py). So the progression
table, the pitches and their titles always agree (Ben, 16 Nov: the pitches said 4-2-3-1 where the per-instance
Sankey had none). Shapes read from a few seconds were mostly noise and were dropped (formation_detect, "shapes per
match and phase")."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from pitchside.app import position_charts as PC
from pitchside.app import report_ui as UI
from pitchside.app.widgets import init
from pitchside.football import formation_detect as FD

SPLITS = ["Phase of play", "Ball position (height)"]   # phase first (Ben, 16 Nov)
VIEWS = ["Most common shape", "2nd most common", "Average of all"]   # no 3rd (Ben, 16 Nov)
LABELS = ["Player", "Role"]                                           # player first (Ben, 16 Nov)


def _keys(split: str) -> tuple[list[str], list[str]]:
    if split.startswith("Ball"):
        return FD.IN_KEYS[4:], FD.OUT_KEYS[4:]
    return FD.IN_KEYS[1:4], FD.OUT_KEYS[1:4][::-1]    # build-up -> finish; low -> high block (Ben, 16 Nov)


HOW = {"match": "", "re-read": "", "kept": " (kept)", "short": " (kept: too short to read)"}


def spell_changes(db, team_id: int, mid: int, names: dict) -> pd.DataFrame:
    """One row per spell of the team's eleven (`formation_detect.spell_lines`): match clock, who came on and off,
    and the shape with and without the ball, marked where the lines carried over rather than re-read."""
    from pitchside.football import window as W
    sp, _ = FD.spell_lines(db, int(team_id), int(mid))
    rows, held = [], ([], [])
    for spell, g in sp.groupby("spell"):
        r = g.set_index("key")
        first = r.iloc[0]
        ons, offs = held[0] + list(first.on), held[1] + list(first.off)
        if spell and not g.frames.any() and spell < sp.spell.max():
            held = (ons, offs)          # no play in it (a leaver and his replacement a few frames apart): fold on
            continue
        held = ([], [])
        h = W.half_of(db, int(mid), int(first.f0)) if spell else None
        on = ", ".join(names.get(p, str(p)) for p in ons if p not in offs)
        off = ", ".join(names.get(p, str(p)) for p in offs if p not in ons)
        shape = {k: (f"{r.at[k, 'formation']}{HOW[r.at[k, 'how']]}" if r.at[k, 'formation'] else "not read")
                 for k in ("In possession", "Out of possession")}
        rows.append({"From": "kick-off" if not spell else (h.clock(int(first.f0)) if h else "half-time"),
                     "Change": "starting eleven" if not spell else " / ".join(
                         x for x in (f"on: {on}" if on else "", f"off: {off}" if off else "") if x),
                     "With the ball": shape["In possession"], "Without the ball": shape["Out of possession"]})
    return pd.DataFrame(rows, columns=["From", "Change", "With the ball", "Without the ball"])


def render(db, chart, team_id: int, team: str, mids: tuple, sample: str, players: pd.DataFrame, length: float,
           width: float, split: str, focus: int | None, colours: tuple[str, str], match_labels: dict,
           wkey: str, one_match: bool = False) -> None:
    """`chart(fig, key, notes=..., caption=...)`: the page's chart helper. `players`: player_id, number,
    short_name. `wkey`: prefix for this block's widget keys (a persisted prefix, e.g. "tm_f_")."""
    from pitchside.football.frames import label
    names = {int(r.player_id): label(r.number, r.short_name) for r in players.itertuples()}
    numbers = {int(r.player_id): (int(r.number) if pd.notna(r.number) else None) for r in players.itertuples()}
    mps = FD.match_phase_shapes(db, int(team_id), tuple(mids))
    if mps.empty:
        st.info("Not enough tracking to read a shape.")
        return
    in_keys, out_keys = _keys(split)
    views = ["This match"] if one_match else VIEWS
    c1, c2 = st.columns([3, 2])
    view = views[0] if one_match else c1.segmented_control(
        "Pitches show", views, key=init(f"{wkey}view", views[0], views),
        help="Most common shape: in each phase, the shape used for most minutes, averaged over the matches that "
             "used it (2nd: the next one). Average of all: every match together.") or views[0]
    label_by = c2.segmented_control("Dots show", LABELS, key=init(f"{wkey}labels2", LABELS[0], LABELS),
                                    help="Role: the role each player had in the match (from his whole-match "
                                         "position map, so the same in and out of possession). Player: the shirt "
                                         "number of whoever played that role most.") or LABELS[0]

    # 1. progressions: the two most common shapes per phase, then match by match (Ben, 16 Nov) ------------------
    n_all = mps.match_id.nunique()
    hover = {(int(r.match_id), r.key): f"{match_labels.get(int(r.match_id), r.match_id)}<br>{PC.short_key(r.key)}: "
             f"<b>{r.formation}</b> over {r.minutes:.0f} min" + (f" (close to {r.runner_up})" if r.close else "")
             for r in mps.itertuples()}
    c1, c2 = st.columns(2, gap="medium")
    for col, keys, word in ((c1, in_keys, "with"), (c2, out_keys, "without")):
        tops = []
        for rank_, lab in ((0, "Most common"), (1, "2nd most common")):
            row = {}
            for k in keys:
                rs = FD.ranked_shapes(mps, k)
                if len(rs) > rank_:
                    row[k] = rs.formation.iloc[rank_]
                    r_ = rs.iloc[rank_]
                    hover[(f"top{rank_}", k)] = f"{PC.short_key(k)}: <b>{r_.formation}</b> in {r_.n_matches} of " \
                                                f"{n_all} matches, {100 * r_.share:.0f}% of the minutes"
            if row and not (one_match and rank_):
                tops.append((lab, row))
        prog = FD.match_progressions(mps, keys)
        paths = prog.dropna().apply(tuple, axis=1).value_counts()
        notes = []
        if len(paths) and paths.iloc[0] > 1:
            notes.append(f"Most common path: {' → '.join(paths.index[0])} ({paths.iloc[0]} of {len(prog)} matches)")
        elif len(prog) > 1:
            notes.append("No path repeated: each match went its own way")
        with col:
            chart(PC.progression_table(prog, match_labels, keys, [] if one_match else tops,
                                       f"{team}: shape {word} the ball",
                                       f"{sample} | " + ("" if one_match else "the two most common shapes in each "
                                                         + ("third" if split.startswith("Ball") else "phase")
                                                         + " (by minutes), then each match"), hover),
                  f"prog_{word}_{split}_{wkey}{len(mids)}", notes=notes)

    if one_match:
        changes = spell_changes(db, int(team_id), int(mids[0]), names)
        if len(changes) > 1:
            UI.heading("Shape after each change", "with and without the ball, read for the players on the pitch "
                       "(Playback's formation lines follow it)")
            st.dataframe(changes, hide_index=True, width="stretch", height=35 * (len(changes) + 1) + 3)
            st.caption("The pitches below are the whole match. After each substitution the lines carry over (a "
                       "substitute takes the line of the player he replaced) unless the new players' own average "
                       "spots fit a shape clearly better: the same eleven read twice often differs, so a small "
                       "difference isn't taken as a change. Under 2 minutes in a context is too short to read.")

    # 2. the ten roles in each phase or third ---------------------------------------------------------------------
    rank = {"Most common shape": 0, "2nd most common": 1}.get(view)
    L3 = length / 2 - length / 3
    band = {"own third": (-length / 2, -L3), "middle third": (-L3, L3), "final third": (L3, length / 2)}
    for side_, keys_, colour in (("With the ball", in_keys, colours[0]), ("Without the ball", out_keys, colours[1])):
        UI.heading(side_, ("the same roles on every pitch, " if label_by == "Role" else "shirt numbers, ")
                   + "named under each dot by where they stood in that shape | attacking left to right")
        cols = st.columns(len(keys_), gap="small")
        for c, k in zip(cols, keys_):
            with c:
                if rank is None:
                    use, what = tuple(mids), (sample if one_match else f"all {n_all} matches")
                else:
                    ranked = FD.ranked_shapes(mps, k)
                    if len(ranked) <= rank:
                        st.caption(f"{PC.short_key(k)}: no {view.lower()}.")
                        continue
                    r_ = ranked.iloc[rank]
                    use = r_.matches
                    what = f"{r_.formation} in {r_.n_matches} of {n_all} match{'es' if n_all > 1 else ''}"
                shapes, who, _ = FD.role_shapes(db, int(team_id), tuple(use))
                sh, m = FD.read_shape(shapes[shapes.key == k])
                if sh.empty or m["formation"] is None:
                    st.caption(f"{PC.short_key(k)}: not enough play.")
                    continue
                mins = float(mps[(mps.key == k) & mps.match_id.isin(use)].minutes.sum())
                sub = f"{what} | {mins:.0f} min in play"
                chart(PC.role_pitch(sh, who[who.key == k], names, numbers, colour, f"{PC.short_key(k)}: "
                                    f"{m['formation']}", sub, length, width,
                                    band.get(k.split("ball in ")[-1]) if split.startswith("Ball") else None, focus,
                                    label_by.lower()), f"rolepitch_{k}_{wkey}{view}_{focus}_{label_by}")

    # 3. back line and length against the league (back line on a pitch: Ben, 16 Nov) ------------------------------
    league = FD.league_role_lines(db)
    shapes_all, _, _ = FD.role_shapes(db, int(team_id), tuple(mids))
    mine = FD.role_lines(shapes_all)
    if len(league) and len(mine):
        keys = ["In possession"] + in_keys + ["Out of possession"] + out_keys
        # two back-line definitions (PLAN.md phase 4): the shape's back-line roles (default: neither repeated clearly
        # better between a team's matches, 18 Nov, so the existing one stays) or the four deepest outfielders, read
        # twice a second as the match report's Timeline and Playback read them (football/measures.py)
        bl_opts = ["roles", "deepest"]
        bl = st.segmented_control(
            "Back line", bl_opts, format_func={"roles": "Back-line roles", "deepest": "Four deepest"}.get,
            key=init(f"{wkey}bldef", "roles", bl_opts),
            help="Back-line roles: the back line of the shape the ten roles make in that phase. Four deepest: the four "
                 "outfield players nearest their own goal, twice a second, averaged (as the Timeline and Playback draw "
                 "it).") or "roles"
        if bl == "deepest":
            from pitchside.football import measures as M
            b_league, b_mine = M.league_lines(db), M.team_lines(db, int(team_id), mids)
            how = "four deepest outfielders, twice a second"
        else:
            b_league, b_mine, how = league, mine, "the shape's back-line roles"
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            chart(PC.line_strips(b_league, int(team_id), dict(zip(b_mine.key, b_mine.back_line)), keys, "back_line",
                                 colours[0], f"{team}: back line height",
                                 f"{sample} vs every team's average | {how} | m from halfway, on the pitch", "highest",
                                 length=length), f"strip_back_{bl}_{split}_{wkey}{len(mids)}")
        with c2:
            chart(PC.line_strips(league, int(team_id), dict(zip(mine.key, mine.length)), keys, "length",
                                 colours[0], f"{team}: length, back to front",
                                 f"{sample} vs every team's average | deepest to highest outfield role", "longest"),
                  f"strip_len_{split}_{wkey}{len(mids)}")
    st.caption("How it's read. Roles: each player's role in each match is the SkillCorner role template nearest his "
               "whole-match position map (Hadi Sotudeh's method, as in the player Position section), the same in "
               "and out of possession. A match's shape in a phase: its ten roles at their average spots over all its "
               "time in that phase, cut by depth into the lines of each formation (each line at its own height) and "
               "named after the one whose lines are tightest, so the label is the shape you see. Checked 16 Nov: read over a few seconds, the shape changed "
               "from one moment to the next two times in three, so shapes are read per match; even then build-up "
               "and a high block (a few minutes a match) are less settled than create, finish or a medium block. "
               "Minutes are in-play only, so they don't add up to 90.")
