"""Match report numbers against the real Cup data (skipped on machines without it)."""
import pytest

from pitchside.football import report as R

MID = 1886347  # Auckland FC 2-0 Newcastle, checked by hand 13 Nov 2026


@pytest.fixture(scope="module")
def db(cup):
    return cup[1]


def test_supported(db):
    assert R.supported(db)


def test_raw_event_coordinates_are_the_attacking_frame(db):
    """passes() uses SkillCorner's raw x/y as the attacking frame: they must equal tracking coordinates x direction."""
    d = db.df(f"""WITH {R._dirs(MID)}
        SELECT max(abs(e.x_end - e.end_x * d.d)) dx, max(abs(e.y_end - e.end_y * d.d)) dy
        FROM events e JOIN dirs d ON d.team_id = e.team_id AND d.period = e.period
        WHERE e.match_id = {MID} AND e.type = 'player_possession'""")
    assert d.dx.iloc[0] < 0.01 and d.dy.iloc[0] < 0.01


def test_reception_point_is_where_the_receiver_starts(db):
    d = db.df(f"""SELECT avg(abs(p.player_targeted_x_reception - q.x_start)) dx FROM events p
        JOIN events q ON q.match_id = p.match_id AND q.type = 'player_possession' AND q.player_id = p.player_targeted_id
         AND q.frame_start BETWEEN p.frame_end AND p.frame_end + 40
        WHERE p.match_id = {MID} AND p.type = 'player_possession' AND p.pass_outcome = 'successful'""")
    assert d.dx.iloc[0] < 0.5


def test_possession_and_tilt_sum_to_100(db):
    s = R.summary(db, MID).set_index("measure")
    for row in ("Possession %", "Field tilt %"):
        assert abs(s.loc[row, "home"] + s.loc[row, "away"] - 100) < 1e-6


def test_counts_reconcile(db):
    s = R.summary(db, MID).set_index("measure")
    p = R.passes(db, MID)
    m = R.info(db, MID)
    assert s.loc["Passes completed", "home"] == int((p[p.team_id == m.home_id]).complete.sum())
    assert s.loc["Shots", "home"] + s.loc["Shots", "away"] == len(R.shots(db, MID))
    assert s.loc["Goals (official)", "home"] == 2 and s.loc["Goals (official)", "away"] == 0


def test_goals_come_from_the_running_score(db):
    """Auckland's 88' goal has no possession with a goal interruption: it's still counted, without a scorer."""
    c = R.goal_check(db, MID)
    assert c["match"]
    g = R.goals(db, MID)
    assert g.credited.tolist() == [True, False] and g.player.iloc[0] == "N. Moreno"


def test_goal_label_on_the_scorers_own_shot_is_not_trusted(db):
    """Match 2016236: Botic's 19' goal is labelled goal_against on his own shot; the running score credits him."""
    c = R.goal_check(db, 2016236)
    assert c["match"]
    g = R.goals(db, 2016236)
    assert (g.player == "N. Botić").sum() == 3 and not g.own_goal.any()


def test_goal_check_reports_a_goal_missing_from_the_events(db):
    c = R.goal_check(db, 1899585)
    assert not c["match"] and sum(c["found"].values()) == 2 and sum(c["official"].values()) == 3


def test_pass_network_uses_starters_until_first_change(db):
    m = R.info(db, MID)
    nodes, edges, meta = R.pass_network(db, MID, m.home_id)
    assert len(nodes) == 11 and meta["end"] > meta["start"]
    assert set(edges.player_id) | set(edges.target_id) <= set(nodes.player_id)
    gk = nodes[nodes.role_acronym == "GK"].iloc[0]
    assert gk.x < -20  # the keeper sits deep in the attacking frame


def test_network_skips_an_early_injury_change(db):
    """Western United (2016236) changed at 13': the network uses its longest unchanged spell instead."""
    m = R.info(db, 2016236)
    nodes, _, meta = R.pass_network(db, 2016236, m.home_id)
    assert len(nodes) == 11 and meta["to_min"] - meta["from_min"] > 30 and meta["from_min"] > 10


def test_timeline_has_every_minute_for_both_teams(db):
    t = R.timeline(db, MID)
    assert t.groupby("team_id").minute.nunique().min() >= 90


@pytest.mark.slow
def test_figure_renders(db):
    from pitchside.football import report_fig
    png = report_fig.png(db, MID, dpi=40)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
