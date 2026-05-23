import json
from typing import Dict, Any, Optional

import models
from services.analytics import impact_from_category_counts


def admin_dashboard_data() -> Dict[str, Any]:
    metrics = models.get_admin_dashboard_metrics()
    impact = impact_from_category_counts(metrics["waste_distribution"])
    metrics["total_co2_saved_kg"] = impact["co2_saved_kg"]
    metrics["total_plastic_reduced_kg"] = impact["plastic_reduced_kg"]
    metrics["total_energy_saved_kwh"] = impact["energy_saved_kwh"]
    return metrics


def create_challenge_from_form(form: Dict[str, Any]) -> None:
    models.create_challenge(
        title=form.get("title", "").strip(),
        description=form.get("description", "").strip(),
        target=int(form.get("target", 1)),
        reward_points=int(form.get("reward_points", 50)),
        start_date=form.get("start_date"),
        end_date=form.get("end_date"),
        challenge_type=form.get("challenge_type", "scan"),
        target_category=form.get("target_category") or None,
    )


def update_challenge_from_form(challenge_id: int, form: Dict[str, Any]) -> None:
    models.update_challenge(
        challenge_id=challenge_id,
        title=form.get("title", "").strip(),
        description=form.get("description", "").strip(),
        target=int(form.get("target", 1)),
        reward_points=int(form.get("reward_points", 50)),
        challenge_type=form.get("challenge_type", "scan"),
        target_category=form.get("target_category") or None,
        start_date=form.get("start_date"),
        end_date=form.get("end_date"),
    )


def create_learning_content_from_form(form: Dict[str, Any]) -> None:
    models.create_learning_content(
        title=form.get("title", "").strip(),
        category=form.get("category", "").strip(),
        content=form.get("content", "").strip(),
        content_type=form.get("type", "guide"),
    )


def update_learning_content_from_form(content_id: int, form: Dict[str, Any]) -> None:
    models.update_learning_content(
        content_id=content_id,
        title=form.get("title", "").strip(),
        category=form.get("category", "").strip(),
        content=form.get("content", "").strip(),
        content_type=form.get("type", "guide"),
    )


def create_quiz_question_from_form(form: Dict[str, Any]) -> None:
    options_text = form.get("options", "")
    options = [opt.strip() for opt in options_text.splitlines() if opt.strip()]
    models.create_quiz_question(
        question=form.get("question", "").strip(),
        options=json.dumps(options),
        correct_answer=form.get("correct_answer", "").strip(),
        category=form.get("category", "").strip(),
    )


def filtered_classifications(filters: Dict[str, Optional[str]]):
    return models.get_filtered_classifications(
        category=filters.get("category") or None,
        username=filters.get("username") or None,
        start_date=filters.get("start_date") or None,
        end_date=filters.get("end_date") or None,
    )
