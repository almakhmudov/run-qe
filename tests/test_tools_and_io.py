import json

import extract_keywords
import extract_namelists_src
import qeio
from conftest import FIX, ROOT


def test_extract_mini_def():
    t = extract_keywords.parse_def(FIX / "mini_INPUT_TEST.def")
    ctl = t["namelists"]["CONTROL"]
    assert set(ctl) == {"calculation", "celldm", "alpha_mix", "nr1", "nr2", "hidden_in_branch"}
    assert ctl["calculation"]["options"] == ["'scf'", "'nscf'", "'bands'"]
    assert ctl["calculation"]["default"] == "'scf'"
    assert ctl["celldm"]["dimension"] == {"start": "1", "end": "6"}
    assert ctl["nr1"]["type"] == "INTEGER"
    assert t["cards"]["K_POINTS"]["flags"] == ["tpiba", "automatic", "gamma"]


def test_shipped_tables_complete():
    for v in ("6.8", "7.5"):
        pw = json.loads((ROOT / "data" / f"keywords_pw_{v}.json").read_text())
        assert pw["version"] == v and "calculation" in pw["namelists"]["CONTROL"]
    pw68 = json.loads((ROOT / "data" / "keywords_pw_6.8.json").read_text())
    pw75 = json.loads((ROOT / "data" / "keywords_pw_7.5.json").read_text())
    assert "lda_plus_u" in pw68["namelists"]["SYSTEM"]
    assert "lda_plus_u" not in pw75["namelists"]["SYSTEM"]
    assert "HUBBARD" in pw75["cards"] and "HUBBARD" not in pw68["cards"]


def test_diff_tables():
    a = {"namelists": {"S": {"x": {"type": "REAL", "default": "1", "options": [], "status": ""}}},
         "cards": {}}
    b = {"namelists": {"S": {"x": {"type": "REAL", "default": "2", "options": [], "status": ""},
                             "y": {"type": "REAL", "default": "", "options": [], "status": ""}}},
         "cards": {"C": {"flags": []}}}
    d = extract_keywords.diff_tables(a, b)
    assert d["added"] == ["S.y"] and d["default_changed"][0]["name"] == "S.x"
    assert d["cards_added"] == ["C"]


def test_namelist_source_reader(tmp_path):
    f = tmp_path / "x.f90"
    f.write_text("  NAMELIST / inputpp / outdir, prefix, & ! comment\n      seedname\n")
    assert extract_namelists_src.namelists_in(f) == {"inputpp": ["outdir", "prefix", "seedname"]}


def test_parser_handles_comments_and_indices():
    p = qeio.parse_qe_input("&system\n ibrav=2, celldm(1)=10.2 ! c\n title='a=b, c'\n/\n"
                            "ATOMIC_SPECIES\n Si 28 Si.UPF\n")
    s = p["namelists"]["SYSTEM"]
    assert s["celldm(1)"]["value"] == 10.2 and s["celldm(1)"]["base"] == "celldm"
    assert s["title"]["value"] == "a=b, c"
    assert qeio.card(p, "ATOMIC_SPECIES")["lines"] == ["Si 28 Si.UPF"]


def test_neb_input_split():
    text = ("BEGIN\nBEGIN_PATH_INPUT\n&PATH\n  num_of_images = 5\n/\nEND_PATH_INPUT\n"
            "BEGIN_ENGINE_INPUT\n&CONTROL\n prefix='h'\n/\n&SYSTEM\n ibrav=0, nat=1, ntyp=1, ecutwfc=20\n/\n"
            "&ELECTRONS\n/\nATOMIC_SPECIES\n H 1 H.UPF\nBEGIN_POSITIONS\nFIRST_IMAGE\n"
            "ATOMIC_POSITIONS (bohr)\n H 0 0 0\nLAST_IMAGE\nATOMIC_POSITIONS (bohr)\n H 1 0 0\n"
            "END_POSITIONS\nEND_ENGINE_INPUT\nEND\n")
    p = qeio.parse_qe_input(text)
    assert qeio.detect_executable(p) == "neb"
    assert qeio.get(p, "PATH", "num_of_images") == 5
    assert p["engine"]["namelists"]["CONTROL"]["prefix"]["value"] == "h"


def test_yaml_subset():
    cfg = qeio.load_config(ROOT / "config.example.yaml")
    assert cfg["site"]["launcher"] == "srun"
    assert cfg["site"]["modules"] == ["quantum-espresso/7.5"]
    assert cfg["slurm"]["ntasks_per_node"] == 32 and cfg["slurm"]["exclusive"] is False
    assert cfg["slurm"]["extra_directives"] == []


def test_version_mapping():
    assert qeio.nearest_supported("6.7") == "6.8"
    assert qeio.nearest_supported("7.3.1") == "7.5"
    assert qeio.detect_version("     Program PWSCF v.7.5 starts on  4Dec2026") == "7.5"
