from notiz2paper.recognize.confidence import Evidence, assess, worse


def test_worse_order():
    assert worse("gruen", "gelb") == "gelb"
    assert worse("rot", "gelb") == "rot"
    assert worse("gruen", "gruen") == "gruen"


def test_all_agree_and_verified_is_green():
    color, reasons = assess(Evidence(n_passes=3, level="einig", verify_ok=True))
    assert color == "gruen" and reasons == []


def test_majority_is_yellow_and_names_other_reading():
    color, reasons = assess(Evidence(n_passes=3, level="mehrheit", minority_readings=[r"\zeta"]))
    assert color == "gelb"
    assert any(r"\zeta" in r for r in reasons)


def test_disagreement_is_red():
    assert assess(Evidence(n_passes=3, level="uneinig"))[0] == "rot"


def test_single_pass_level_is_ignored():
    # Bei nur einem Durchlauf gibt es keinen Vergleich – das Niveau allein macht nichts rot.
    assert assess(Evidence(n_passes=1, level="uneinig"))[0] == "gruen"


def test_illegible_is_red():
    color, reasons = assess(Evidence(n_passes=3, illegible=True))
    assert color == "rot" and "unleserlich" in reasons[0]


def test_markers_and_self_doubt_are_yellow():
    assert assess(Evidence(unsure_markers=1))[0] == "gelb"
    assert assess(Evidence(self_unsure=1))[0] == "gelb"
    assert assess(Evidence(type_disagreement=True))[0] == "gelb"


def test_render_error_is_red():
    assert assess(Evidence(render_error="Missing $"))[0] == "rot"


def test_verifier_contradiction_on_green_gives_yellow_on_yellow_gives_red():
    ev = Evidence(n_passes=3, level="einig", verify_ok=False, verify_sure_diffs=["v statt \\nu"])
    assert assess(ev)[0] == "gelb"
    ev2 = Evidence(n_passes=3, level="mehrheit", verify_ok=False, verify_sure_diffs=["v statt \\nu"])
    assert assess(ev2)[0] == "rot"


def test_verifier_unsure_is_yellow():
    ev = Evidence(verify_ok=False, verify_unsure_diffs=["Index?"])
    color, reasons = assess(ev)
    assert color == "gelb" and "Index?" in reasons[-1]


def test_plausibility_can_be_switched_off():
    ev = Evidence(plausibility=["Freie Indizes links {a} ≠ rechts {b}"])
    assert assess(ev)[0] == "gelb"
    assert assess(ev, use_plausibility=False)[0] == "gruen"
