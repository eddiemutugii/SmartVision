from typing import Dict


CO2_KG_PER_PLASTIC_ITEM = 0.1
PLASTIC_KG_REDUCED_PER_ITEM = 0.05
ENERGY_KWH_SAVED_PER_ITEM = 0.2


def impact_from_category_counts(category_counts: Dict[str, int]) -> Dict[str, float]:
    plastic_count = int(category_counts.get("Plastic", 0))
    total_items = int(sum(category_counts.values()))
    return {
        "co2_saved_kg": round(plastic_count * CO2_KG_PER_PLASTIC_ITEM, 2),
        "plastic_reduced_kg": round(plastic_count * PLASTIC_KG_REDUCED_PER_ITEM, 2),
        "energy_saved_kwh": round(total_items * ENERGY_KWH_SAVED_PER_ITEM, 2),
    }
