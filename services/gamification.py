from datetime import date
from typing import Dict, List, Any


BADGES = [
    {"name": "Beginner Recycler", "threshold": 100},
    {"name": "Eco Warrior", "threshold": 300},
    {"name": "Zero Waste Pro", "threshold": 600},
]

EVENT_POINTS = {
    "upload": 10,
    "recycle": 20,
    "challenge_complete": 50,
}


def badges_for_points(points: int) -> List[str]:
    return [badge["name"] for badge in BADGES if points >= badge["threshold"]]


def default_weekly_challenges(today: date) -> List[Dict[str, Any]]:
    week_start = today
    week_end = today
    return [
        {
            "title": "Scan 5 Items",
            "description": "Upload and scan 5 waste items this week.",
            "target": 5,
            "reward_points": 50,
            "start_date": week_start,
            "end_date": week_end,
            "challenge_type": "scan",
            "target_category": None,
        },
        {
            "title": "Recycle 3 Plastics",
            "description": "Record 3 recycling actions for plastic items this week.",
            "target": 3,
            "reward_points": 50,
            "start_date": week_start,
            "end_date": week_end,
            "challenge_type": "recycle_category",
            "target_category": "Plastic",
        },
    ]
