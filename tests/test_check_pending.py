"""What ConsequenceManager.check_pending returns: the waiting consequences, each with its
id, its text (`consequence`) and what it waits for (`triggers`)."""

from lib.consequence_manager import ConsequenceManager


def test_check_pending_returns_a_list(dcc_world):
    pending = ConsequenceManager(dcc_world).check_pending()
    assert isinstance(pending, list)


def test_check_pending_has_active_consequences(dcc_world):
    pending = ConsequenceManager(dcc_world).check_pending()
    assert len(pending) >= 1, "DCC fixture has active consequences"


def test_each_consequence_uses_the_real_schema(dcc_world):
    for c in ConsequenceManager(dcc_world).check_pending():
        assert c["id"] and c["consequence"]
        assert all(t["type"] and t["match"] for t in c["triggers"]) and c["triggers"]


def test_known_consequence_present(dcc_world):
    texts = " ".join(
        c.get("consequence", "") for c in ConsequenceManager(dcc_world).check_pending()
    )
    assert ("Squeeks" in texts) or ("Nightstalker" in texts)
