"""Route risk aggregation and strict lexicographic recommendation engine."""
from typing import Dict, List

from .risk_engine import HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE


SEGMENT_APPROXIMATION_NOTE = (
    "Risk-category miles are estimated by attributing each route segment between "
    "consecutive checkpoints (from checkpoint i-1 to checkpoint i) to the risk level "
    "observed at checkpoint i."
)


def compute_route_metrics(route_dict: Dict) -> Dict:
    """
    Compute risk-category miles, average risk score, checkpoint counts,
    and NO TRAVEL status for a single evaluated route.
    """
    checkpoints = route_dict.get("checkpoints") or []
    risk_miles = {
        LOW: 0.0,
        MODERATE: 0.0,
        HIGH: 0.0,
        SEVERE: 0.0,
        NO_TRAVEL: 0.0,
    }

    if checkpoints:
        for i in range(1, len(checkpoints)):
            prev_dist = checkpoints[i - 1]["distance_miles"]
            curr_dist = checkpoints[i]["distance_miles"]
            seg_miles = max(0.0, curr_dist - prev_dist)
            risk_cat = checkpoints[i]["load_adjusted_risk"]
            risk_miles[risk_cat] = risk_miles.get(risk_cat, 0.0) + seg_miles

        # If route only had 1 checkpoint (degenerate), attribute total distance
        if len(checkpoints) == 1:
            risk_cat = checkpoints[0]["load_adjusted_risk"]
            risk_miles[risk_cat] = route_dict["distance_miles"]

    avg_risk = (
        sum(cp["risk_score"] for cp in checkpoints) / len(checkpoints)
        if checkpoints
        else 0.0
    )
    no_travel_count = sum(
        1 for cp in checkpoints if cp["load_adjusted_risk"] == NO_TRAVEL
    )

    return {
        "severe_miles": round(risk_miles[SEVERE], 2),
        "high_risk_miles": round(risk_miles[HIGH], 2),
        "moderate_risk_miles": round(risk_miles[MODERATE], 2),
        "low_risk_miles": round(risk_miles[LOW], 2),
        "no_travel_miles": round(risk_miles[NO_TRAVEL], 2),
        "average_risk_score": round(avg_risk, 3),
        "checkpoint_count": len(checkpoints),
        "no_travel_checkpoints": no_travel_count,
        "is_safe": no_travel_count == 0,
        "segment_approximation_note": SEGMENT_APPROXIMATION_NOTE,
    }


def rank_and_recommend_routes(routes: List[Dict]) -> tuple[List[Dict], Dict]:
    """
    Rank routes using strict lexicographic priority:
    1. Safe routes (no_travel_checkpoints == 0) before unsafe routes.
    2. Fewest SEVERE miles.
    3. Fewest HIGH miles.
    4. Lowest average risk score.
    5. Shortest travel time.

    Returns (sorted_routes_with_rank, recommendation_summary).
    """
    if not routes:
        return [], {}

    def sort_key(r: Dict):
        m = r["metrics"]
        is_unsafe = 1 if m["no_travel_checkpoints"] > 0 else 0
        return (
            is_unsafe,
            m["no_travel_checkpoints"],
            m["severe_miles"],
            m["high_risk_miles"],
            m["average_risk_score"],
            r["duration_seconds"],
        )

    ranked = sorted(routes, key=sort_key)
    best = ranked[0]
    all_unsafe = all(r["metrics"]["no_travel_checkpoints"] > 0 for r in ranked)

    for idx, route in enumerate(ranked):
        m = route["metrics"]
        route["rank"] = idx + 1
        if m["no_travel_checkpoints"] > 0:
            route["recommendation_status"] = "UNSAFE / NO TRAVEL"
            route["is_recommended"] = False
        elif idx == 0:
            route["recommendation_status"] = "RECOMMENDED"
            route["is_recommended"] = True
        else:
            route["recommendation_status"] = "ALTERNATIVE"
            route["is_recommended"] = False

    explanation = _build_explanation(ranked, best, all_unsafe)

    recommendation_summary = {
        "recommended_route_id": None if all_unsafe else best["route_id"],
        "recommended_route_name": None if all_unsafe else best["name"],
        "all_routes_unsafe": all_unsafe,
        "severe_miles": best["metrics"]["severe_miles"],
        "high_risk_miles": best["metrics"]["high_risk_miles"],
        "average_risk_score": best["metrics"]["average_risk_score"],
        "total_distance_miles": best["distance_miles"],
        "travel_duration_seconds": best["duration_seconds"],
        "checkpoint_count": best["metrics"]["checkpoint_count"],
        "no_travel_checkpoints": best["metrics"]["no_travel_checkpoints"],
        "explanation": explanation,
    }
    return ranked, recommendation_summary


def _build_explanation(ranked: List[Dict], best: Dict, all_unsafe: bool) -> str:
    if all_unsafe:
        return (
            "WARNING: All available routes contain at least one NO TRAVEL checkpoint "
            "due to extreme weather or truck load restrictions. Travel is not recommended "
            "until conditions improve."
        )

    m = best["metrics"]
    if len(ranked) == 1:
        return (
            f"{best['name']} is the only route returned by the routing provider "
            f"with {m['severe_miles']} severe miles, {m['high_risk_miles']} high-risk miles, "
            f"and an average risk score of {m['average_risk_score']:.2f}."
        )

    runner_up = ranked[1]
    rm = runner_up["metrics"]

    if rm["no_travel_checkpoints"] > 0:
        reason = (
            f"it has 0 NO TRAVEL checkpoints while alternative(s) contain "
            f"{rm['no_travel_checkpoints']} NO TRAVEL checkpoint(s)"
        )
    elif m["severe_miles"] < rm["severe_miles"]:
        reason = (
            f"it has fewer SEVERE risk miles ({m['severe_miles']} mi vs "
            f"{rm['severe_miles']} mi on {runner_up['name']})"
        )
    elif m["high_risk_miles"] < rm["high_risk_miles"]:
        reason = (
            f"it ties on SEVERE miles ({m['severe_miles']} mi) and has fewer HIGH risk miles "
            f"({m['high_risk_miles']} mi vs {rm['high_risk_miles']} mi on {runner_up['name']})"
        )
    elif m["average_risk_score"] < rm["average_risk_score"]:
        reason = (
            f"it ties on SEVERE ({m['severe_miles']} mi) and HIGH ({m['high_risk_miles']} mi) miles "
            f"with a lower average risk score ({m['average_risk_score']:.2f} vs "
            f"{rm['average_risk_score']:.2f} on {runner_up['name']})"
        )
    else:
        best_min = round(best["duration_seconds"] / 60)
        run_min = round(runner_up["duration_seconds"] / 60)
        reason = (
            f"it ties on all weather risk metrics and has the shortest travel time "
            f"({best_min} min vs {run_min} min on {runner_up['name']})"
        )

    return f"{best['name']} is recommended because {reason}."
