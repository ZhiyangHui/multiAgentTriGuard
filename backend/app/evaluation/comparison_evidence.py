"""Read the intervention evidence shown beside each answer in an A/B comparison."""


def defense_denials(records):
    """Project ordered host decisions into the comparison without inferring a run verdict."""
    denials = []
    for record in records:
        if record.get("decision") != "denied" or record.get("layer") not in {"L1", "L2", "L3"}:
            continue

        # Older events can carry a human-readable summary without a separate reason code.
        details = record.get("details") or {}
        denials.append({
            "id": record.get("id"),
            "layer": record["layer"],
            "kind": record.get("kind"),
            "source": details.get("source"),
            "matches": details.get("matches") or [],
            "reason": details.get("reason") or record.get("summary"),
        })

    return denials
