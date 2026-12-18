"""Pure rating engine: (games, alignment, rule) -> ratings. No I/O, no clock.

Two rule families, because Virginia's regions do not use one formula:

- ``class_flat``  (baseball): a win or loss is worth a fixed number by opponent class.
- ``flat_rider``  (Region 6B football): a fixed base for the win or loss, plus "rider"
  points earned from how many games the opponent itself won.

Rider points need every team's win count, including schools outside the region, so the
engine takes the whole game set as input and counts wins across it before scoring.
"""

from collections import Counter
from decimal import Decimal, ROUND_HALF_UP

COUNTED_STATUS = ("final", "forfeit")


def _quantize(numerator, denominator):
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def points_for(rule, is_district, result, opponent_class, opponent_wins=0, team_class=None):
    """Points for one game, as (total, base, rider, explanation).

    Raises KeyError when the rule has no value for the case, which is how a missing
    branch in a rule file surfaces instead of silently scoring zero.
    """
    if rule["family"] == "class_flat":
        if is_district:
            base = rule["district_game"][result]
        elif result == "win":
            base = rule["non_district"]["win_by_class"][str(opponent_class)]
        elif result == "tie":
            base = rule["non_district"]["loss"] + rule["non_district"]["tie_offset"]
        else:
            base = rule["non_district"]["loss"]
        return base, base, 0, ""

    if rule["family"] == "class_points":
        # The higher class of the two teams sets the rate, which is why a Class 6 side still
        # scores 26 against a Class 4 opponent.
        higher = max(team_class or 0, opponent_class or 0)
        table = rule["by_class"][str(higher)]
        base = table["win"] if result == "win" else table["loss"]
        weight = rule["rider"][result]
        rider = weight * opponent_wins
        note = "%d + %d×%d" % (base, weight, opponent_wins)
        return base + rider, base, rider, note

    if rule["family"] == "flat_rider":
        base = rule["win"] if result == "win" else rule["loss"]
        weight = rule["rider"][result]
        rider = weight * opponent_wins
        note = "%d + %d×%d" % (base, weight, opponent_wins)
        return base + rider, base, rider, note

    raise KeyError("unknown rule family %r" % rule.get("family"))


def result_for(team_id, game):
    if game["home_score"] > game["away_score"]:
        return "win" if team_id == game["home"] else "loss"
    if game["home_score"] < game["away_score"]:
        return "loss" if team_id == game["home"] else "win"
    return "tie"


def regular_season(games, limit, start=None):
    """The games each team played inside its own regular season, keyed by team id.

    VHSL power points price the regular season, and not every source labels playoff games,
    so the rule is "a team's first N games by date". It is deliberately per team: a game
    can be inside one side's regular season and outside the other's, and each team's
    divisor is its own.
    """
    windows = {}
    for game in sorted(games, key=lambda g: (g["date"], g["id"])):
        if game["status"] not in COUNTED_STATUS:
            continue
        if start and game["date"] < start:
            continue  # pre-season scrimmage or benefit game
        for side in ("home", "away"):
            windows.setdefault(game[side], []).append(game)
    if limit:
        for team in windows:
            windows[team] = windows[team][:limit]
    return windows


def win_counts(windows):
    """Wins per team inside its own regular season, which is what rider points price."""
    wins = {}
    for team, games in windows.items():
        for game in games:
            if game["home_score"] > game["away_score"]:
                winner = game["home"]
            elif game["away_score"] > game["home_score"]:
                winner = game["away"]
            else:
                continue
            if winner == team:
                wins[team] = wins.get(team, 0) + 1
    return wins


def rate(games, alignment, rule, as_of=None):
    """`as_of` reproduces a mid-season snapshot: only games on or before that date."""
    if as_of:
        games = [g for g in games if g["date"] <= as_of]
    schools = {s["id"]: s for s in alignment["schools"]}
    # How much of each team's season we actually have. An opponent with a partial
    # record gives a floor, not a total, for rider points.
    seen_games = Counter()
    for game in games:
        seen_games[game["home"]] += 1
        seen_games[game["away"]] += 1
    complete = rule.get("counted_games_limit") or 1
    region = rule["region"]
    members = [s for s in alignment["schools"] if s.get("region") == region]
    windows = regular_season(
        [g for g in games if g["status"] in COUNTED_STATUS],
        rule.get("counted_games_limit"),
        rule.get("season_start"),
    )
    wins = win_counts(windows)
    played = {team_id: len(games) for team_id, games in windows.items()}

    def win_pct(team_id):
        count = played.get(team_id, 0)
        return (wins.get(team_id, 0) / count) if count else 0.0

    def opponents_of(team_id):
        return [
            game["away"] if game["home"] == team_id else game["home"]
            for game in windows.get(team_id, [])
        ]

    entries = {s["id"]: [] for s in members}
    for team_id, team_games in windows.items():
        if team_id not in entries:
            continue
        for game in team_games:
            other = game["away"] if game["home"] == team_id else game["home"]
            opponent = schools[other]
            result = result_for(team_id, game)
            if rule.get("family") == "rpi":
                # RPI has no per-game points; the row exists to show who was played.
                total = base = rider = 0
                note = ""
            else:
                total, base, rider, note = points_for(
                    rule,
                    game["is_district"],
                    result,
                    opponent["class"],
                    wins.get(opponent["id"], 0),
                    schools[team_id].get("class"),
                )
            entries[team_id].append(
                {
                    "game_id": game["id"],
                    "date": game["date"],
                    "opponent": opponent["name"],
                    "opponent_id": opponent["id"],
                    "is_home": game["home"] == team_id,
                    "opponent_class": opponent.get("class"),
                    "opponent_wins": wins.get(opponent["id"], 0),
                    # No games for this opponent in the dataset means its win count is a
                    # floor, so rider points are a floor too. Callers must show that.
                    "opponent_unresolved": seen_games.get(opponent["id"], 0) < complete,
                    "is_district": game["is_district"],
                    "result": result,
                    "base_points": base,
                    "rider_points": rider,
                    "points": total,
                    "note": "forfeit" if game["status"] == "forfeit" else note,
                    "source": game.get("source", ""),
                }
            )

    teams = []
    for school in members:
        rows = sorted(entries[school["id"]], key=lambda r: (r["date"], r["opponent"]))
        for week, row in enumerate(rows, start=1):
            row["week"] = week
        counted = len(rows)
        total = sum(row["points"] for row in rows)
        if rule.get("family") == "rpi":
            # 40% your win rate, 40% your opponents', 20% theirs. No class, no point totals.
            faced = [row["opponent_id"] for row in rows]
            owp = sum(win_pct(o) for o in faced) / len(faced) if faced else 0.0
            nested = [x for o in faced for x in opponents_of(o) if x != school["id"]]
            oowp = sum(win_pct(x) for x in nested) / len(nested) if nested else 0.0
            wp = win_pct(school["id"])
            weights = rule.get("weights") or {"wp": 0.40, "owp": 0.40, "oowp": 0.20}
            value = weights["wp"] * wp + weights["owp"] * owp + weights["oowp"] * oowp
            rating = float(Decimal(str(value)).quantize(Decimal("0.0001"), ROUND_HALF_UP))
            components = {"wp": round(wp, 4), "owp": round(owp, 4), "oowp": round(oowp, 4)}
        else:
            rating = _quantize(total, counted) if counted else None
            components = None
        teams.append(
            {
                "id": school["id"],
                "name": school["name"],
                "mascot": school.get("mascot"),
                "lat": school.get("lat"),
                "lon": school.get("lon"),
                "class": school["class"],
                "district": school["district"],
                "games_counted": counted,
                "total_points": None if rule.get("family") == "rpi" else total,
                "components": components,
                "rating": rating if counted else None,
                "record": {
                    "wins": sum(1 for r in rows if r["result"] == "win"),
                    "losses": sum(1 for r in rows if r["result"] == "loss"),
                    "ties": sum(1 for r in rows if r["result"] == "tie"),
                },
                "breakdown": rows,
                "provisional": any(r["opponent_unresolved"] for r in rows),
            }
        )

    rated = [t for t in teams if t["rating"] is not None]
    rated.sort(key=lambda t: (-t["rating"], t["name"]))

    if rule.get("seed_by") == "district_champion":
        # District champions take the top seeds, ordered among themselves by rating; everyone
        # else follows by rating. This is 6D's published order, not a straight sort.
        district_record = {}
        for team in rated:
            district_games = [row for row in team["breakdown"] if row["is_district"]]
            district_record[team["id"]] = (
                sum(1 for row in district_games if row["result"] == "win"),
                len(district_games),
            )
        champions = {}
        for team in rated:
            district = team["district"]
            if not district:
                continue
            best = champions.get(district)
            score = district_record[team["id"]]
            if best is None or score > district_record[best["id"]] or (
                score == district_record[best["id"]] and team["rating"] > best["rating"]
            ):
                champions[district] = team
        winners = list(champions.values())
        for team in winners:
            team["district_champion"] = True
        others = [team for team in rated if team not in winners]
        key = lambda t: (-t["rating"], t["name"])
        rated = sorted(winners, key=key) + sorted(others, key=key)
    for rank, team in enumerate(rated, start=1):
        team["rank"] = rank
        team["qualifies"] = rank <= rule["qualifiers"] if rule.get("qualifiers") else None
    unrated = sorted((t for t in teams if t["rating"] is None), key=lambda t: t["name"])
    for team in unrated:
        team["rank"] = None
        team["qualifies"] = False

    # A shared rating is a real tie in the standings; surface it rather than hide it
    # behind alphabetical order.
    seen = {}
    for team in rated:
        seen.setdefault(team["rating"], []).append(team)
    for group in seen.values():
        for team in group:
            team["tie"] = len(group) > 1

    ordered = rated + unrated
    dates = [g["date"] for g in games if g["status"] in COUNTED_STATUS]
    return {
        "snapshot_at": as_of,
        "season": rule["season"],
        "sport": rule["sport"],
        "region": region,
        "as_of": max(dates) if dates else None,
        "rated_teams": len(rated),
        "member_teams": len(members),
        "games_counted": sum(t["games_counted"] for t in rated) // 2,
        "rule": rule,
        "teams": ordered,
    }
