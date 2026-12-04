"""Pure rating engine: (games, alignment, rule) -> ratings. No I/O, no clock."""

from decimal import Decimal, ROUND_HALF_UP

COUNTED_STATUS = ("final", "forfeit")


def _quantize(numerator, denominator):
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def points_for(rule, is_district, result, opponent_class):
    """Power points for one game. Raises KeyError if the rule has no value."""
    if is_district:
        return rule["district_game"][result]
    non_district = rule["non_district"]
    if result == "win":
        return non_district["win_by_class"][str(opponent_class)]
    if result == "tie":
        return non_district["loss"] + non_district["tie_offset"]
    return non_district["loss"]


def result_for(team_id, game):
    if game["home_score"] > game["away_score"]:
        return "win" if team_id == game["home"] else "loss"
    if game["home_score"] < game["away_score"]:
        return "loss" if team_id == game["home"] else "win"
    return "tie"


def rate(games, alignment, rule):
    schools = {s["id"]: s for s in alignment["schools"]}
    region = rule["region"]
    members = [s for s in alignment["schools"] if s.get("region") == region]

    entries = {s["id"]: [] for s in members}
    for game in games:
        if game["status"] not in COUNTED_STATUS:
            continue
        for side, other in (("home", "away"), ("away", "home")):
            team_id = game[side]
            if team_id not in entries:
                continue
            opponent = schools[game[other]]
            result = result_for(team_id, game)
            entries[team_id].append(
                {
                    "game_id": game["id"],
                    "date": game["date"],
                    "opponent": opponent["name"],
                    "opponent_class": opponent["class"],
                    "is_district": game["is_district"],
                    "result": result,
                    "points": points_for(rule, game["is_district"], result, opponent["class"]),
                    "note": "forfeit" if game["status"] == "forfeit" else "",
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
        teams.append(
            {
                "id": school["id"],
                "name": school["name"],
                "class": school["class"],
                "district": school["district"],
                "games_counted": counted,
                "total_points": total,
                "rating": _quantize(total, counted) if counted else None,
                "record": {
                    "wins": sum(1 for r in rows if r["result"] == "win"),
                    "losses": sum(1 for r in rows if r["result"] == "loss"),
                    "ties": sum(1 for r in rows if r["result"] == "tie"),
                },
                "breakdown": rows,
            }
        )

    rated = [t for t in teams if t["rating"] is not None]
    rated.sort(key=lambda t: (-t["rating"], t["name"]))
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
