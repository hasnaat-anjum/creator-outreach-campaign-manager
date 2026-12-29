"""Creator vetting score and fair-rate estimation.

Benchmarks are deliberately simple, documented rules of thumb (typical
mid-tier engagement rates and base CPMs per platform), not scraped data —
the point is an explainable sanity check before you pay anyone, with the
reasons spelled out so a human can overrule it.
"""

# Typical engagement rate (% of followers) for a healthy mid-tier account.
ENGAGEMENT_BENCHMARK = {"instagram": 3.0, "tiktok": 5.0, "youtube": 4.0,
                        "x": 1.5, "linkedin": 2.0, "facebook": 1.0}
# Base cost per 1,000 views (cents) for a sponsored post, before the
# engagement adjustment.
BASE_CPM_CENTS = {"instagram": 1000, "tiktok": 400, "youtube": 2000,
                  "x": 1500, "linkedin": 5000, "facebook": 2000}
# Typical views as a fraction of followers, used when avg_views is unknown.
VIEW_RATIO_BENCHMARK = {"instagram": 0.30, "tiktok": 0.80, "youtube": 0.25,
                        "x": 0.20, "linkedin": 0.15, "facebook": 0.10}


def expected_views(creator):
    if creator.get("avg_views"):
        return creator["avg_views"]
    ratio = VIEW_RATIO_BENCHMARK[creator["platform"]]
    return int(creator.get("followers", 0) * ratio)


def estimated_engagements(creator):
    """Engagement rate is defined here as % of followers."""
    return creator.get("followers", 0) * creator.get("engagement_rate", 0) / 100.0


def fair_rate(creator):
    """Estimated fair rate range + how the quoted rate compares.

    estimate = expected_views/1000 * base CPM * engagement factor, where
    the factor is engagement/benchmark clamped to 0.5–1.8. The fair range
    is 70%–140% of the estimate.
    """
    platform = creator["platform"]
    views = expected_views(creator)
    benchmark = ENGAGEMENT_BENCHMARK[platform]
    ratio = (creator.get("engagement_rate", 0) / benchmark) if benchmark else 0
    factor = min(1.8, max(0.5, ratio)) if creator.get("engagement_rate") else 0.5
    estimate = int(round(views / 1000 * BASE_CPM_CENTS[platform] * factor))
    low, high = int(round(estimate * 0.7)), int(round(estimate * 1.4))
    quoted = creator.get("rate_cents", 0)
    if not quoted:
        verdict = "unknown"
    elif quoted < low:
        verdict = "underpriced"
    elif quoted > high:
        verdict = "overpriced"
    else:
        verdict = "fair"
    engagements = estimated_engagements(creator)
    return {
        "expected_views": views,
        "estimate_cents": estimate,
        "low_cents": low,
        "high_cents": high,
        "quoted_cents": quoted,
        "verdict": verdict,
        "quoted_cpm_cents": (quoted * 1000 / views) if quoted and views else None,
        "quoted_cpe_cents": (quoted / engagements) if quoted and engagements else None,
        "benchmark_cpm_cents": BASE_CPM_CENTS[platform],
    }


def grade_for(score):
    return ("A" if score >= 85 else "B" if score >= 70 else
            "C" if score >= 55 else "D" if score >= 40 else "F")


def vet_creator(creator):
    """Score 0–100: engagement 35, views/followers 25, contact 10,
    rate sanity 15, profile completeness 15. Returns score, grade,
    human-readable reasons and fake-follower risk flags."""
    platform = creator["platform"]
    followers = creator.get("followers", 0)
    views = creator.get("avg_views", 0)
    engagement = creator.get("engagement_rate", 0)
    benchmark = ENGAGEMENT_BENCHMARK[platform]
    reasons, risks = [], []

    # Engagement vs benchmark (35)
    ratio = engagement / benchmark if benchmark else 0
    engagement_points = 35 * min(ratio, 1.25) / 1.25
    reasons.append(f"engagement {engagement:.2f}% vs {platform} benchmark "
                   f"{benchmark:.1f}% ({ratio:.2f}x) -> {engagement_points:.0f}/35")

    # Views / followers (25)
    view_ratio = (views / followers) if followers else 0
    view_benchmark = VIEW_RATIO_BENCHMARK[platform]
    if views and followers:
        view_points = 25 * min(view_ratio / view_benchmark, 1.25) / 1.25
        reasons.append(f"avg views {views:,} = {view_ratio:.1%} of followers "
                       f"(typical ~{view_benchmark:.0%}) -> {view_points:.0f}/25")
    else:
        view_points = 0
        reasons.append("avg views or followers missing -> 0/25")

    # Contactability (10)
    contact_points = 10 if creator.get("email") else 0
    reasons.append("email on file -> 10/10" if contact_points
                   else "no email on file -> 0/10")

    # Rate sanity (15)
    rate = fair_rate(creator)
    if not rate["quoted_cents"]:
        rate_points = 7
        reasons.append("no quoted rate to sanity-check -> 7/15")
    elif rate["verdict"] == "fair":
        rate_points = 15
        reasons.append("quoted rate inside the fair range -> 15/15")
    elif rate["verdict"] == "underpriced":
        rate_points = 12
        reasons.append("quoted rate below the fair range (good value, "
                       "confirm scope) -> 12/15")
    else:
        over = rate["quoted_cents"] / rate["high_cents"] if rate["high_cents"] else 0
        rate_points = max(0, 15 - int((over - 1) * 20))
        reasons.append(f"quoted rate above the fair range ({over:.2f}x the "
                       f"top) -> {rate_points}/15")

    # Completeness (15): niche, location, tags = 5 each
    completeness = sum(5 for field in ("niche", "location", "tags")
                       if creator.get(field))
    reasons.append(f"profile completeness (niche/location/tags) -> {completeness}/15")

    # Fake-follower / quality risk flags
    if followers >= 100_000 and engagement < 0.5:
        risks.append(f"very low engagement ({engagement:.2f}%) for "
                     f"{followers:,} followers — possible bought followers")
    elif ratio and ratio < 0.3 and followers >= 10_000:
        risks.append(f"engagement is only {ratio:.2f}x the {platform} "
                     "benchmark — check audience quality")
    if followers >= 10_000 and views and view_ratio < 0.02:
        risks.append(f"avg views are only {view_ratio:.1%} of followers — "
                     "audience may be inactive or bought")
    if engagement > 15:
        risks.append(f"engagement {engagement:.2f}% is unusually high — "
                     "verify it is not engagement-pod / giveaway driven")
    if not creator.get("email"):
        risks.append("no email — outreach depends on DMs only")

    score = int(round(engagement_points + view_points + contact_points
                      + rate_points + completeness))
    score = max(0, min(100, score))
    return {"score": score, "grade": grade_for(score),
            "reasons": reasons, "risk_flags": risks, "fair_rate": rate}
