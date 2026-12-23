from engine import filter as class_filter


def test_the_decision_records_the_suppression():
    decision = class_filter.decide("nmap")
    assert decision["suppressed"] == ["missing_header"]
