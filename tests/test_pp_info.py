import pp_info
import qeio
from conftest import FIX


def test_upf_v2_nc():
    i = pp_info.read_upf(FIX / "Si.test-nc.UPF")
    assert i["element"] == "Si" and i["kind"] == "NC" and not i["fully_relativistic"]
    assert i["has_atomic_wfc"] is True and i["has_full_wfc"] is False
    assert i["suggested_ecutwfc_ry"] == 24.0 and i["suggested_ecutrho_ry"] == 96.0
    assert pp_info.functional_family(i["functional"]) == "pbe"


def test_upf_v2_fr_without_wavefunctions():
    i = pp_info.read_upf(FIX / "Si.test-fr-nowfc.UPF")
    assert i["fully_relativistic"] and i["has_atomic_wfc"] is False


def test_upf_v1():
    i = pp_info.read_upf(FIX / "Si.test-v1.UPF")
    assert i["upf_version"] == "1" and i["element"] == "Si" and i["kind"] == "NC"
    assert i["number_of_wfc"] == 2 and i["z_valence"] == 4.0
    assert pp_info.functional_family(i["functional"]) == "lda"


def test_cutoffs_and_md5(capsys):
    cut = pp_info.load_cutoffs(FIX / "cutoffs_sssp_v1.json")
    assert cut["Fe"]["ecutwfc"] == 90.0 and cut["Fe"]["ecutrho"] == 1080.0
    code = pp_info.main([str(FIX / "Fe.test-us.UPF"), "--cutoffs", str(FIX / "cutoffs_sssp_v1.json")])
    out = capsys.readouterr().out
    assert code == 0 and "MISMATCH" not in out and "library 90.0/1080.0" in out
    code = pp_info.main([str(FIX / "Si.test-nc.UPF"), "--cutoffs", str(FIX / "cutoffs_sssp_v1.json")])
    assert code == 1 and "MD5 MISMATCH" in capsys.readouterr().out


def test_input_vs_pps():
    text = (FIX / "pw_si_scf.in").read_text().replace("ecutwfc = 30.0",
                                                      "ecutwfc = 20.0\n  lspinorb = .true., noncolin = .true.")
    parsed = qeio.parse_qe_input(text)
    rep = qeio.Report()
    pp_info.check_input_against_pps(parsed, str(FIX), rep)
    msgs = " ".join(m for _, m in rep.items)
    assert "below the generator's suggestion" in msgs
    assert "no fully relativistic PP" in msgs


def test_hybrid_relax_with_uspp_fails():
    text = (FIX / "pw_dftu_new.in").read_text().replace("'scf'", "'relax'").replace(
        "nspin = 2", "input_dft = 'hse', nspin = 2")
    parsed = qeio.parse_qe_input(text)
    rep = qeio.Report()
    pp_info.check_input_against_pps(parsed, str(FIX), rep)
    assert any(l == "FAIL" and "forces are not implemented" in m for l, m in rep.items)
