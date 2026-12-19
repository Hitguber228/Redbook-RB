from src.database.db import db_manager
from src.services import phenology_service as ps


def test_phenology_events_and_helpers():
    seen_ids = set()
    assert len(ps.EVENTS) == 12
    for m in range(1, 13):
        evs = ps.EVENTS[m]
        assert 2 <= len(evs) <= 3
        for ev in evs:
            assert ev["id"] not in seen_ids
            seen_ids.add(ev["id"])

    all_sp = db_manager.get_species()
    counts = ps.month_counts(all_sp)
    assert len(counts) == 12
    assert all(c > 0 for c in counts)
    assert ps.season_of(12) == "winter"

    for sp in all_sp[:15]:
        m = sp["phenology_months"][0]
        assert ps.season_role(sp, m, "ru")
        assert ps.season_role(sp, m, "be")
