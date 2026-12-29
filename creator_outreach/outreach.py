"""Outreach message templates + follow-up scheduling.

Cadence: pitch on day 0. No reply after 3 days -> follow-up 1, after 7
days total -> follow-up 2, after 14 days total -> suggest marking the
creator ghosted and moving on. ``mark_contacted`` records each send.
"""
from datetime import date

from .money import format_money

TEMPLATES = {
    "pitch": (
        "Hi {creator_name},\n\n"
        "I found your {platform} ({handle}) while researching {niche} creators "
        "and your content is exactly the style our audience trusts.\n\n"
        "I'm running the {campaign} campaign for {brand} and would love to book "
        "you for a {deliverable}. Budget for this is {fee}, plus product to keep. "
        "You keep full creative control — we only ask for honest disclosure "
        "(#ad) and one round of factual checks before posting.\n\n"
        "Interested? I can send the brief and timeline today.\n\n"
        "Thanks,\n{your_name}"
    ),
    "follow-up-1": (
        "Hi {creator_name}, just floating this back up — the {campaign} "
        "campaign for {brand} is booking {deliverable} slots this week and "
        "your {niche} content on {platform} is top of our list at {fee}.\n\n"
        "Worth a quick look at the brief? No pressure either way.\n\n"
        "Thanks,\n{your_name}"
    ),
    "follow-up-2": (
        "Hi {creator_name}, last note from me on {campaign} ({brand}). "
        "We're finalising creators for the {deliverable} this week at {fee}. "
        "If the timing is wrong, a quick 'not now' is totally fine — and if "
        "you'd like, I'll keep you first in line for the next campaign.\n\n"
        "Thanks,\n{your_name}"
    ),
}

TEMPLATE_NAMES = tuple(TEMPLATES)


class _Safe(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def render_template(name, creator, campaign=None, assignment=None,
                    your_name="Hasnaat Anjum", fee_cents=None):
    """Fill merge fields; unknown fields stay visible as {field} so a
    half-filled message is obvious before sending."""
    if name not in TEMPLATES:
        raise ValueError(f"unknown template {name!r}; expected one of {', '.join(TEMPLATE_NAMES)}")
    campaign = campaign or {}
    assignment = assignment or {}
    if fee_cents is None:
        fee_cents = assignment.get("fee_cents") or creator.get("rate_cents", 0)
    fields = _Safe(
        creator_name=creator.get("name", ""),
        handle="@" + creator.get("handle", ""),
        niche=creator.get("niche") or "your niche",
        platform=creator.get("platform", ""),
        brand=campaign.get("brand") or "our brand",
        campaign=campaign.get("name") or "our upcoming campaign",
        deliverable=assignment.get("deliverable") or "post",
        fee=format_money(fee_cents) if fee_cents else "a fair rate we agree together",
        your_name=your_name,
    )
    return TEMPLATES[name].format_map(fields)


def mark_contacted(creator, on=None):
    """Record an outreach send: status -> contacted (unless already further
    along the pipeline), date + count updated. Returns the creator."""
    on = on or date.today()
    creator["last_contacted"] = on.isoformat()
    creator["outreach_count"] = creator.get("outreach_count", 0) + 1
    if creator.get("status") in ("prospect", "ghosted"):
        creator["status"] = "contacted"
    return creator


def follow_up_due(creator, today=None):
    """Which follow-up is due for a contacted creator with no reply?

    Returns 'follow-up-1', 'follow-up-2', 'suggest-ghosted' or None.
    Based on days since the last send and how many sends have happened:
    send 1 + 3 days -> follow-up-1; send 2 + 4 more days (7 total) ->
    follow-up-2; send 3 + 7 more days (14 total), or 14+ days of silence
    after any send -> suggest-ghosted.
    """
    today = today or date.today()
    if creator.get("status") != "contacted" or not creator.get("last_contacted"):
        return None
    days = (today - date.fromisoformat(creator["last_contacted"])).days
    sends = creator.get("outreach_count", 1)
    if days >= 14:
        return "suggest-ghosted"
    if sends >= 3 and days >= 7:
        return "suggest-ghosted"
    if sends == 2 and days >= 4:
        return "follow-up-2"
    if sends <= 1 and days >= 7:
        return "follow-up-2"
    if sends <= 1 and days >= 3:
        return "follow-up-1"
    return None


def follow_ups_due(creators, today=None):
    """[(creator, action)] for everyone who needs a nudge today."""
    due = []
    for creator in creators:
        action = follow_up_due(creator, today)
        if action:
            due.append((creator, action))
    return due
