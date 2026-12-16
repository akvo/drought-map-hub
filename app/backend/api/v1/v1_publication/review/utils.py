"""Aggregation core for the "This month review queue" screens (DIH-10 Phase C).

``build_rows`` computes the per-administration dataset once; the stats, table
and map endpoints all slice it. Every field is real aggregation: over
Publication + Review for the review progress, and over the satellite x station
comparison in ``v1_weather.confidence`` for the confidence score.

Confidence-availability contract (DIH-10 D-5): confidence is shown only when
the ``weather`` module is on AND its backend can actually produce scores. When
either is false every row carries ``confidence: null`` and
``meta.confidence_enabled`` is false, so the frontend renders progress-only
with no Confidence column, toggle or bulk-accept banner — rather than a column
full of dashes. When confidence IS available a score of 0 means an input was
missing for that administration, with the reason in ``meta`` — never a
placeholder standing in for one.

Ported from the Eswatini hub; adapted to the generic hub schema: the hub stores
one composite ``Raster`` per publication (no per-indicator component rasters —
those arrive with the Insights backend, Phase D), ``Review`` has no
``completed_at``, and ``SystemUser`` has no ``technical_working_group`` until
the citizen-science expansion (Phase E).
"""
from api.v1.v1_publication.models import (
    Administration,
    Publication,
    Review,
)
from api.v1.v1_publication.constants import DroughtCategory
from utils.modules import module_enabled


def confidence_enabled() -> bool:
    """The confidence framework runs only with the weather module on."""
    return module_enabled("weather")


def confidence_available(publication) -> bool:
    """True only when the weather module is on AND this publication has
    computable confidence scores, so the frontend shows the Confidence column
    only when it has something real to put in it (not a column of dashes).

    The generic hub lacks the per-indicator component rasters the score needs
    (Phase D), so a weather-on deployment still degrades to progress-only.

    ponytail: recomputes _publication_scores (cheap here — the generic hub's
    confidence backend raises at once). Thread it out of build_rows if a
    weather-on deployment ever makes the stats endpoint hot.
    """
    return _publication_scores(publication) is not None


def _publication_scores(publication):
    """Confidence scores for the publication, or ``None`` when unavailable.

    ``None`` (the weather-off contract: rows get ``confidence: null``) when the
    weather module is disabled, or when the confidence framework cannot run
    yet. The score's satellite side reads per-indicator component rasters
    (``publication.rasters``), which the generic hub does not store — it keeps
    one composite ``Raster`` per publication; the component-raster backend
    arrives with Insights (Phase D). Until then a weather-on deployment
    degrades to progress-only rather than erroring the whole review queue.
    """
    if not confidence_enabled():
        return None
    try:
        from api.v1.v1_weather.confidence import publication_confidence
        return publication_confidence(publication)
    except Exception:
        # ponytail: broad by design — this is the degradation boundary for an
        # as-yet-incomplete weather backend; any failure means "no confidence".
        return None


def initials(name):
    """'Ayanda Ropa' -> 'AR'. Avatar label for the validation queue."""
    parts = [p for p in (name or "").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def _category_map(values):
    return {
        v["administration_id"]: v.get("category") for v in (values or [])
    }


def _value_map(values):
    """administration_id -> raw composite CDI value."""
    return {v["administration_id"]: v.get("value") for v in (values or [])}


def recent_publications(anchor, limit=12):
    """The anchor publication plus its ``limit-1`` predecessors by month."""
    return list(
        Publication.objects.filter(year_month__lte=anchor.year_month)
        .order_by("-year_month")[:limit]
    )


def indicator_values(publication, administration_id):
    """Per-indicator percentile ranks for this administration.

    ponytail: the generic hub stores one composite ``Raster`` per publication,
    not the per-indicator component rasters (esi/evi2/sm/spi) REF kept. The
    per-indicator breakdown lands with the Insights/component-raster backend
    (Phase D); until then this is empty rather than fabricated.
    """
    return []


def cdi_history(administration_id, publications):
    """Composite CDI value for this admin across ``publications``,
    oldest -> newest (the chart plots the current month on the far right)."""
    history = []
    for pub in reversed(publications):
        history.append({
            "period": pub.year_month.strftime("%Y-%m"),
            "value": _value_map(pub.initial_values).get(administration_id),
        })
    return history


def reviewer_decision_history(user, administration_id, publications):
    """THIS reviewer's own submitted drought-class picks for this admin,
    newest first. request.user's Review only — never other reviewers."""
    if user is None or not user.is_authenticated:
        return []
    reviews = {
        r.publication_id: r
        for r in Review.objects.filter(
            publication__in=publications, user_id=user.id
        )
    }
    out = []
    for pub in publications:  # newest first
        review = reviews.get(pub.id)
        if not review:
            continue
        suggestion = next(
            (
                s for s in (review.suggestion_values or [])
                if s.get("administration_id") == administration_id
                and s.get("reviewed")
            ),
            None,
        )
        if suggestion is None:
            continue
        # Hub Review has no completed_at; updated_at is the decision time.
        decided = getattr(review, "completed_at", None) or review.updated_at
        out.append({
            "period": pub.year_month.strftime("%Y-%m"),
            "category": suggestion.get("category"),
            "comment": suggestion.get("comment") or "",
            "decided_at": decided.isoformat() if decided else None,
        })
    return out


def build_administration_cdi(publication, administration_id, cdi_class,
                             publications):
    """The individual review page's CDI block: composite score+category,
    per-indicator percentile ranks, and the 12-month history."""
    return {
        "score": _value_map(publication.initial_values).get(
            administration_id
        ),
        "category": cdi_class,
        "indicators": indicator_values(publication, administration_id),
        "history": cdi_history(administration_id, publications),
    }


def _confidence(scores, administration_id, cdi_class):
    """This administration's satellite-vs-station agreement score, 0-5, or
    ``None`` when the weather module is off (weather-off contract).

    An administration the CDI had no signal for is not scoreable at all — there
    is no satellite side to compare the station against — so it short-circuits.
    """
    if scores is None:
        return None  # weather module off -> confidence absent
    # Local imports: only reached with the weather module enabled.
    from api.v1.v1_weather.confidence import not_computable
    from api.v1.v1_weather.constants import CONFIDENCE_NO_SATELLITE_SPI
    if cdi_class is None or cdi_class == DroughtCategory.none:
        return not_computable(CONFIDENCE_NO_SATELLITE_SPI).as_dict()
    computed = scores.get(administration_id)
    if computed is None:
        return not_computable(CONFIDENCE_NO_SATELLITE_SPI).as_dict()
    return computed.as_dict()


def _stations_vs_satellite(confidence):
    """The queue's "Stations vs Satellite" column, from the same comparison.
    ``None`` when confidence is absent (weather module off)."""
    if confidence is None:
        return None
    from api.v1.v1_weather.constants import (
        CONFIDENCE_NO_SATELLITE_TEMPERATURE,
    )
    meta = confidence.get("meta") or {}
    temperature = meta.get("temperature") or {}
    lst = temperature.get("delta")
    return {
        "spi": (meta.get("spi") or {}).get("delta"),
        "lst": lst,
        "lst_reason": (
            None
            if lst is not None
            else meta.get("reason") or CONFIDENCE_NO_SATELLITE_TEMPERATURE
        ),
    }


def _review_status(reviewed_count, total_reviewers):
    if reviewed_count == 0:
        return "not_started"
    if total_reviewers and reviewed_count >= total_reviewers:
        return "fully_reviewed"
    return "partially_reviewed"


def _my_suggestions(publication, user):
    """The requesting reviewer's own suggestion, keyed by administration."""
    if user is None or not user.is_authenticated:
        return {}
    review = publication.reviews.filter(user_id=user.id).first()
    if not review:
        return {}
    return {
        s["administration_id"]: s
        for s in (review.suggestion_values or [])
        if s.get("administration_id") is not None
    }


def build_rows(publication, user=None):
    """One dict per administration in ``initial_values`` (shared core).

    ``user`` is the requesting reviewer: their own suggestion rides on the row
    as ``my_suggestion``.
    """
    initial = _category_map(publication.initial_values)
    validated = _category_map(publication.validated_values)
    total_reviewers = publication.reviews.count()
    admins = Administration.objects.in_bulk(list(initial.keys()))
    mine = _my_suggestions(publication, user)
    # Once for the whole publication, not once per administration. None when
    # the weather module is off or its confidence backend cannot run yet.
    scores = _publication_scores(publication)

    submissions = {}
    for review in publication.reviews.select_related("user").all():
        for s in (review.suggestion_values or []):
            if s.get("reviewed"):
                submissions.setdefault(s["administration_id"], []).append({
                    "user_id": review.user_id,
                    "label": initials(review.user.name),
                    "name": review.user.name or "",
                    # The hub's Technical Working Group is the reviewer's
                    # organization FK (see validation.utils._distinct_twgs).
                    "group": getattr(review.user, "organization_id", None),
                    "category": s.get("category"),
                })

    rows = []
    for administration_id, cdi_class in initial.items():
        row_submissions = submissions.get(administration_id, [])
        categories = [s["category"] for s in row_submissions]
        reviewed_count = len(categories)
        status = _review_status(reviewed_count, total_reviewers)
        admin = admins.get(administration_id)
        my_suggestion = mine.get(administration_id)
        confidence = _confidence(scores, administration_id, cdi_class)
        rows.append({
            "administration_id": administration_id,
            "name": admin.name if admin else None,
            "region": admin.region if admin else None,
            "zone": admin.zone if admin else None,
            "cdi_class": cdi_class,
            "stations_vs_satellite": _stations_vs_satellite(confidence),
            "confidence": confidence,
            "reviews": {
                "completed": reviewed_count,
                "total": total_reviewers,
            },
            "my_suggestion": {
                "category": my_suggestion.get("category"),
                "reviewed": bool(my_suggestion.get("reviewed")),
                "comment": my_suggestion.get("comment") or "",
            } if my_suggestion else None,
            "assigned_score": validated.get(administration_id),
            "review_status": status,
            "disputed": (
                len({c for c in categories if c is not None}) > 1
            ),
            # Admin-only (validation queue). Stripped by public_row.
            "submissions": row_submissions,
        })
    return rows


def public_row(row):
    """Drop admin-only fields before a row reaches a reviewer."""
    return {k: v for k, v in row.items() if k != "submissions"}


def is_mine_reviewed(row):
    """The requesting reviewer has already reviewed this administration."""
    return bool((row.get("my_suggestion") or {}).get("reviewed"))


def _band(row):
    """The row's confidence band, or None when confidence is absent."""
    return (row.get("confidence") or {}).get("band")


def filter_rows(rows, search=None, confidence=None,
                reviewed=None, region=None, zone=None):
    """Apply the review-queue table / map filters over pre-built rows.

    ``reviewed`` is scoped to the requesting reviewer and tri-state: ``None``
    keeps every row, ``True`` is "Review completed", ``False`` is "Awaiting
    review". Rows carry ``my_suggestion`` only when ``build_rows`` is given a
    user, so this filter is reviewer endpoints only.
    """
    def keep(row):
        if search and search.lower() not in (row["name"] or "").lower():
            return False
        if confidence and _band(row) != confidence:
            return False
        if reviewed is not None and is_mine_reviewed(row) != reviewed:
            return False
        if region and row["region"] != region:
            return False
        if zone and row["zone"] != zone:
            return False
        return True

    return [row for row in rows if keep(row)]


def _tally(rows):
    """Raw counters behind the summary — for this month and the previous."""
    counts = {"fully_reviewed": 0, "partially_reviewed": 0, "not_started": 0}
    tally = {
        "total": len(rows),
        "disputed": 0,
        "high_confidence": 0,
        "validated": 0,
        "mine_reviewed": 0,
    }
    for row in rows:
        counts[row["review_status"]] += 1
        if row["disputed"]:
            tally["disputed"] += 1
        # "ready to bulk-accept" — high confidence AND not yet reviewed by the
        # requesting reviewer. Always zero with the weather module off (no
        # band), which is what collapses the bulk-accept banner.
        if _band(row) == "high" and not is_mine_reviewed(row):
            tally["high_confidence"] += 1
        if row["assigned_score"] is not None:
            tally["validated"] += 1
        if is_mine_reviewed(row):
            tally["mine_reviewed"] += 1
    tally.update(counts)
    tally["pending"] = tally["total"] - tally["mine_reviewed"]
    return tally


def _pct(value, total):
    return round(value / total * 100) if total else 0


def _delta(current, previous):
    """Change vs the previous publication. ``None`` when there is none."""
    if previous is None:
        return None
    change = current - previous
    direction = "flat"
    if change > 0:
        direction = "up"
    elif change < 0:
        direction = "down"
    return {"value": change, "direction": direction}


def build_stats(rows, previous_rows=None):
    """Cards + half-doughnut summary derived from ``build_rows`` output."""
    now = _tally(rows)
    was = _tally(previous_rows) if previous_rows is not None else None

    def delta(key):
        return _delta(now[key], was[key] if was else None)

    return {
        "pending_review": {
            "value": now["pending"],
            "label": "awaiting review / sign-off",
            "delta": delta("pending"),
        },
        "disagreements": {
            "value": now["disputed"],
            "label": "disagreement detected",
            "delta": delta("disputed"),
        },
        "high_confidence": {
            "value": now["high_confidence"],
            "label": "ready to bulk-accept",
            "delta": delta("high_confidence"),
        },
        "tinkhundla_reviewed": {
            "value": now["mine_reviewed"],
            "total": now["total"],
            "delta": _delta(
                _pct(now["mine_reviewed"], now["total"]),
                _pct(was["mine_reviewed"], was["total"]) if was else None,
            ),
        },
        "overall_readiness": _pct(now["mine_reviewed"], now["total"]),
        "reviews_collected": {
            "value": now["mine_reviewed"],
            "total": now["total"],
        },
        "status_breakdown": [
            {
                "key": "fully_reviewed",
                "label": "Fully reviewed",
                "value": now["fully_reviewed"],
                "note": "of queue | ready to validate",
                "delta": delta("fully_reviewed"),
            },
            {
                "key": "partially_reviewed",
                "label": "Partially reviewed",
                "value": now["partially_reviewed"],
                "note": "of queue | in progress",
                "delta": delta("partially_reviewed"),
            },
            {
                "key": "not_started",
                "label": "Not started",
                "value": now["not_started"],
                "note": "of queue | awaiting first review",
                "delta": delta("not_started"),
            },
        ],
    }
