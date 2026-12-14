from notiz2paper.profile.glossary import Glossary


def test_default_contains_project_symbols():
    g = Glossary.default()
    syms = g.for_prompt(50)
    for s in ["f(r)", r"\Omega_{H}", r"\kappa", r"\Sigma_{t}", r"\phi_{t}"]:
        assert s in syms


def test_save_load_roundtrip(tmp_path):
    g = Glossary.default()
    g.add(r"r_{+}", "äußerer Horizont")
    p = tmp_path / "glossar.json"
    g.save(p)
    g2 = Glossary.load(p)
    assert [e.latex for e in g2.entries] == [e.latex for e in g.entries]
    assert any(e.beschreibung == "äußerer Horizont" for e in g2.entries)


def test_missing_file_gives_default(tmp_path):
    assert len(Glossary.load(tmp_path / "fehlt.json").entries) == len(Glossary.default().entries)


def test_learn_from_counts_and_adds_frequent_symbols():
    g = Glossary.default()
    formulas = [r"\Omega_{H} J = \kappa A", r"T_{ab} \xi^{b}", r"T_{ab} n^{a}", r"T_{ab} u^{a}"]
    g.learn_from(formulas, min_count=3)
    by = {e.latex: e for e in g.entries}
    assert by[r"\Omega_{H}"].anzahl == 1
    assert "T_{ab}" in by and not by["T_{ab}"].fest
    # selten gesehene Symbole kommen nicht automatisch hinein
    assert "n^{a}" not in by


def test_learn_never_removes_user_entries():
    g = Glossary.default()
    g.learn_from([r"x_{1}"] * 100, max_auto=0)
    assert all(e.fest for e in g.entries)
    assert len(g.entries) == len(Glossary.default().entries)
