"""SYS-005 audit: licence evidence that contradicts itself must never pass as reusable."""
import pytest

from viraltr_scout.license_gate import evaluate_license_text
from viraltr_scout.models import GateDecision, Source
from viraltr_scout.trends.base import ReuseRoute, TrendSignal, route_trend_signal

PASS, REVIEW, REJECT = GateDecision.PASS, GateDecision.REVIEW, GateDecision.REJECT


@pytest.mark.parametrize("name,url,expected", [
    # Conflicts that used to pass as CC0 because CC0 was checked before the NC/ND/SA tokens.
    ("CC0", "https://creativecommons.org/licenses/by-nc/4.0/", REJECT),
    ("CC BY-NC 4.0", "https://creativecommons.org/publicdomain/zero/1.0/", REJECT),
    ("CC0 / CC BY-NC dual", None, REJECT),
    ("Not CC0", None, REJECT),
    # Licence URLs count only on creativecommons.org; a CC name with a foreign licence URL needs review.
    (None, "https://example.com/creativecommons.org/licenses/by/4.0/", REJECT),
    ("Attribution", "https://example.com/custom-eula", REVIEW),
    ("CC BY", "https://creativecommons.org/publicdomain/zero/1.0/", REVIEW),
    ("CC0", "https://creativecommons.org/licenses/by/4.0/", REVIEW),
    # Restrictions in every spelling stay rejected.
    ("Attribution - Share Alike", None, REJECT),
    ("Attribution - Non Commercial", None, REJECT),
    ("Attribution-NoDerivs", None, REJECT),
    ("CC BY NC 4.0", None, REJECT),
    ("Creative Commons Attribution-ShareAlike 4.0 International", None, REJECT),
    (None, "https://creativecommons.org/licenses/by-nd/2.0/", REJECT),
    ("CC BY‑NC 4.0", None, REJECT),
    # Genuine CC0 / CC BY still pass, including spellings that used to be rejected.
    ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/", PASS),
    ("CC0 1.0 Universal", None, PASS),
    (None, "http://creativecommons.org/publicdomain/zero/1.0/deed.en", PASS),
    ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0", PASS),
    ("CC BY 3.0 de", "https://creativecommons.org/licenses/by/3.0/de/deed.en", PASS),
    ("Attribution", None, PASS),
    ("CC-BY-4.0", None, PASS),
    ("Creative Commons Attribution 4.0 International", None, PASS),
    ("CC BY", "http://creativecommons.org/licenses/by/", PASS),
    ("Public Domain", None, REVIEW),
    (None, "https://creativecommons.org/publicdomain/mark/1.0/", REVIEW),
    ("All rights reserved", None, REJECT),
    (None, None, REJECT),
])
def test_license_evidence(name, url, expected):
    assert evaluate_license_text(name, url).decision == expected


@pytest.mark.parametrize("name,route", [
    ("CC BY-NC 4.0", ReuseRoute.TOPIC_ONLY),
    ("cc by-nc-sa", ReuseRoute.TOPIC_ONLY),
    ("CC BY-SA", ReuseRoute.TOPIC_ONLY),
    ("Not CC0 compatible", ReuseRoute.TOPIC_ONLY),
    ("CC BY 4.0", ReuseRoute.LICENSED_B),
    ("CC0", ReuseRoute.LICENSED_B),
])
def test_trend_route_uses_the_same_allow_list(name, route):
    signal = TrendSignal(source=Source.BILIBILI, external_id="x", title="t", source_url="https://example.test",
                         license_name=name)
    assert route_trend_signal(signal) == route
