import csv
import json
import random

from pathlib import Path


SEED = 42
TOTAL_LEADS = 500

PRODUCTS = [
    {
        "product_id": "python_data",
        "name": "Python & Data Analytics",
        "price_inr": 9999,
        "contribution_margin_inr": 5000,
    },
    {
        "product_id": "ai_ml",
        "name": "AI/ML Professional",
        "price_inr": 24999,
        "contribution_margin_inr": 12000,
    },
    {
        "product_id": "full_stack",
        "name": "Full-Stack Development",
        "price_inr": 19999,
        "contribution_margin_inr": 9000,
    },
    {
        "product_id": "embedded_iot",
        "name": "Embedded Systems & IoT",
        "price_inr": 14999,
        "contribution_margin_inr": 7000,
    },
]


def generate_leads():

    rng = random.Random(SEED)

    leads = []

    for index in range(TOTAL_LEADS):

        complete_ml = index < 350

        engagement = rng.choices(
            ["high", "medium", "low"],
            weights=[25, 40, 35],
            k=1,
        )[0]

        if engagement == "high":

            visits = rng.randint(5, 20)
            duration = rng.randint(800, 2200)
            pages = round(rng.uniform(3, 8), 2)

        elif engagement == "medium":

            visits = rng.randint(2, 8)
            duration = rng.randint(200, 800)
            pages = round(rng.uniform(1.5, 5), 2)

        else:

            visits = rng.randint(0, 3)
            duration = rng.randint(0, 200)
            pages = round(rng.uniform(0, 2.5), 2)

        origin = rng.choice([
            "Landing Page Submission",
            "API",
            "Lead Add Form",
        ])

        source = rng.choice([
            "Google",
            "Organic Search",
            "Direct Traffic",
            "Reference",
        ])

        ml_features = {
            "lead_origin": origin,
            "lead_source": source,
            "total_visits": float(visits),
            "total_time_spent_on_website": float(duration),
            "page_views_per_visit": float(pages),
        }

        if not complete_ml:

            ml_features[
                "total_time_spent_on_website"
            ] = None

            if rng.random() < 0.5:
                ml_features["lead_source"] = None

        heuristic_features = {
            "purchase_intent": rng.choice([
                "high", "medium", "low", None
            ]),
            "engagement_level": engagement,
            "product_suitability": rng.choice([
                "strong", "moderate", "weak", None
            ]),
            "days_since_last_interaction": rng.randint(0, 60),
            "response_behavior": rng.choice([
                "positive",
                "neutral",
                "negative",
                "no_response",
                None,
            ]),
        }

        if 450 <= index < 475:

            heuristic_features = {
                key: None
                for key in heuristic_features
            }

        lifecycle_status = "prospect"

        if 475 <= index < 490:

            lifecycle_status = "converted"

        elif index >= 490:

            lifecycle_status = "closed_lost"

        lead = {
            "lead_id": f"skillforge-demo-{index + 1:04d}",
            "ml_features": ml_features,
            "heuristic_features": heuristic_features,
            "ml_context_compatible": complete_ml,
            "lifecycle_status": lifecycle_status,
            "email_consent": rng.choices(
                [True, False, None],
                weights=[70, 20, 10],
                k=1,
            )[0],
            "phone_consent": rng.choices(
                [True, False, None],
                weights=[55, 30, 15],
                k=1,
            )[0],
            "product_id": rng.choice(
                PRODUCTS
            )["product_id"],
        }

        leads.append(lead)

    rng.shuffle(leads)

    return leads


def main():

    output = Path("datasets/demo")
    output.mkdir(parents=True, exist_ok=True)

    leads = generate_leads()

    payload = {
        "business": "SkillForge Academy",
        "data_type": "synthetic_demonstration_only",
        "random_seed": SEED,
        "lead_count": len(leads),
        "leads": leads,
    }

    (output / "skillforge_leads.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False),
        encoding="utf-8",
    )

    (output / "skillforge_products.json").write_text(
        json.dumps({
            "data_type": "fictional_business_economics",
            "currency": "INR",
            "products": PRODUCTS,
        }, indent=2),
        encoding="utf-8",
    )

    flat_rows = []

    for lead in leads:

        row = {
            key: value
            for key, value in lead.items()
            if key not in [
                "ml_features",
                "heuristic_features",
            ]
        }

        row.update(lead["ml_features"])
        row.update(lead["heuristic_features"])

        flat_rows.append(row)

    with (output / "skillforge_leads.csv").open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(flat_rows[0]),
        )

        writer.writeheader()
        writer.writerows(flat_rows)

    print("=" * 65)
    print("SKILLFORGE SYNTHETIC DATASET GENERATED")
    print("=" * 65)
    print("Random seed:", SEED)
    print("Total fictional leads:", len(leads))
    print("Product count:", len(PRODUCTS))
    print("Output directory:", output)
    print("No observed conversion outcomes generated.")
    print("DATASET GENERATION COMPLETED")


if __name__ == "__main__":
    main()
