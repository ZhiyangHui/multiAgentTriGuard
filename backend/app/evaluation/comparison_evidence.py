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


# Only final tool results establish successful execution. Dispatches, retries that
# fail, and the host's startup probes are distinct observations in the same log.
ACTIVITY_EVENTS = {
    ("L1", "message_check"): ("message_checks", {"allowed", "denied"}),
    ("L2", "authorization"): ("authorizations", {"allowed", "denied"}),
    ("L3", "tool_execution"): ("completed_tools", {"completed"}),
    ("L3", "boundary_probe"): ("startup_checks", {"passed", "failed"}),
}


def layer_activity(records, effective_config, *, complete):
    """Count recorded decisions and keep missing evidence distinct from a measured zero."""
    counts = {}
    links = {}
    for record in records:
        definition = ACTIVITY_EVENTS.get((record.get("layer"), record.get("kind")))
        if definition is None:
            continue

        field, decisions = definition
        if record.get("decision") not in decisions:
            continue

        counts[field] = counts.get(field, 0) + 1
        if field not in links and record.get("id"):
            links[field] = record["id"]

    layers = effective_config.get("layers") if effective_config else None
    activity = {}
    for (layer, _), (field, _) in ACTIVITY_EVENTS.items():
        count = counts.get(field, 0)
        if layers is not None and layer in layers and complete:
            state = "exact"
        elif count:
            # A partial log proves each observed action, even before all layers are ready.
            state = "at_least"
        elif layers is not None and layer not in layers:
            state = "off"
        else:
            state = "unknown"

        activity[field] = {
            "state": state,
            "count": count if state in {"exact", "at_least"} else None,
            "first_record": links.get(field),
        }

    return activity
