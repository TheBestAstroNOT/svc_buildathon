import json
import random

from datetime import datetime, timedelta, timezone
from pathlib import Path


SEED = 43

AS_OF = datetime(
    2026, 12, 14, 0, 0, 0,
    tzinfo=timezone.utc,
)


def generate_contact_states(leads):

    rng = random.Random(SEED)

    states = []

    ordered = sorted(
        leads,
        key=lambda lead: lead["lead_id"],
    )

    for lead in ordered:

        lead_id = lead["lead_id"]

        verified = rng.random() < 0.92

        global_opt_out = rng.choices(
            [False, True, None],
            weights=[90, 6, 4],
            k=1,
        )[0]

        pending_outreach = rng.choices(
            [False, True, None],
            weights=[90, 7, 3],
            k=1,
        )[0]

        contacts = []

        if verified:

            count = rng.choices(
                [0, 1, 2, 3, 4, 5],
                weights=[25, 25, 20, 15, 10, 5],
                k=1,
            )[0]

            for index in range(count):

                action = rng.choice([
                    "send_email",
                    "phone_call",
                    "webinar_invite",
                ])

                hours_ago = rng.randint(
                    1,
                    45 * 24,
                )

                occurred_at = (
                    AS_OF
                    - timedelta(hours=hours_ago)
                )

                contacts.append({
                    "event_id": (
                        f"{lead_id}-contact-{index + 1}"
                    ),
                    "action": action,
                    "occurred_at": occurred_at.isoformat(),
                })

        contacts.sort(
            key=lambda event: event["occurred_at"]
        )

        states.append({
            "lead_id": lead_id,
            "as_of": AS_OF.isoformat(),
            "global_opt_out": global_opt_out,
            "history_verified": verified,
            "pending_outreach": pending_outreach,
            "completed_contacts": contacts,
        })

    return states


def main():

    directory = Path("datasets/demo")

    dataset = json.loads(
        (directory / "skillforge_leads.json")
        .read_text(encoding="utf-8")
    )

    states = generate_contact_states(
        dataset["leads"]
    )

    report = {
        "business": "SkillForge Academy",
        "data_type": "synthetic_contact_history",
        "random_seed": SEED,
        "as_of": AS_OF.isoformat(),
        "total_leads": len(states),
        "contact_states": states,
    }

    path = directory / "skillforge_contact_history.json"

    path.write_text(
        json.dumps(
            report,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("SYNTHETIC CONTACT HISTORY GENERATED")
    print("Random seed:", SEED)
    print("Fixed scenario time:", AS_OF.isoformat())
    print("Customer count:", len(states))
    print("Output:", path)


if __name__ == "__main__":
    main()
