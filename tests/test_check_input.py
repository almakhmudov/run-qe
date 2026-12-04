import json

import pytest

import check_input
from conftest import FIX


def levels(rep):
    return [l for l, _ in rep.items]


def messages(rep, level=None):
    return " | ".join(m for l, m in rep.items if level is None or l == level)


@pytest.mark.parametrize("version", ["6.8", "7.5"])
def test_clean_scf_passes(version):
    rep, exe, ver = check_input.run(FIX / "pw_si_scf.in", version=version)
    assert exe == "pw" and ver == version
    assert "FAIL" not in levels(rep), rep.text()


def test_bad_input_reports_each_problem():
    rep, _, _ = check_input.run(FIX / "pw_bad.in", version="7.5")
    fails = messages(rep, "FAIL")
    assert "ecutwfcc" in fails and "did you mean ecutwfc" in fails
    assert "PPCG" in fails
    assert "&IONS" in fails                      # relax without &IONS
    assert "CELL_PARAMETERS" in fails            # ibrav = 0 without the card
    assert "'Ge' not defined" in fails
    assert "starting_magnetization" in fails
    assert "lspinorb" in fails
    assert "atoms 1 and 2" in fails              # 0.1 A apart
    assert rep.exit_code() == 1


def test_ppcg_only_rejected_in_75():
    rep, _, _ = check_input.run(FIX / "pw_bad.in", version="6.8")
    assert "PPCG" not in messages(rep, "FAIL")


def test_old_hubbard_syntax_fails_on_75_passes_on_68():
    rep75, _, _ = check_input.run(FIX / "pw_dftu_old.in", version="7.5")
    assert "obsolete since QE 7.1" in messages(rep75, "FAIL")
    rep68, _, _ = check_input.run(FIX / "pw_dftu_old.in", version="6.8")
    assert "FAIL" not in levels(rep68), rep68.text()


def test_new_hubbard_card_fails_on_68_passes_on_75():
    rep68, _, _ = check_input.run(FIX / "pw_dftu_new.in", version="6.8")
    assert "HUBBARD" in messages(rep68, "FAIL")
    rep75, _, _ = check_input.run(FIX / "pw_dftu_new.in", version="7.5")
    assert "FAIL" not in levels(rep75), rep75.text()


def test_hybrid_nscf_version_dependent():
    rep68, _, _ = check_input.run(FIX / "pw_hse_nscf.in", version="6.8")
    assert "hybrid XC not allowed" in messages(rep68, "FAIL")
    rep75, _, _ = check_input.run(FIX / "pw_hse_nscf.in", version="7.5")
    assert "FAIL" not in levels(rep75)
    assert "hybrid nscf/bands" in messages(rep75, "WARN")


def test_version_from_output_header():
    rep, _, ver = check_input.run(FIX / "pw_si_scf.in", qe_output=FIX / "qe_testsuite_pw_pbe0_scf.out")
    assert ver == "7.5"                          # v7.0 maps to the 7.x tables
    assert "7.0" in messages(rep, "INFO")


def test_ph_and_pw2wannier90_detection():
    rep, exe, _ = check_input.run(FIX / "ph_gamma.in", version="7.5")
    assert exe == "ph" and "FAIL" not in levels(rep), rep.text()
    rep, exe, _ = check_input.run(FIX / "pw2wan_75.in", version="7.5")
    assert exe == "pw2wannier90" and "FAIL" not in levels(rep), rep.text()
    rep, exe, _ = check_input.run(FIX / "pw2wan_75.in", version="6.8")
    assert "atom_proj" in messages(rep, "FAIL")  # added after 6.8


def test_pseudo_dir_checks():
    rep, _, _ = check_input.run(FIX / "pw_dftu_new.in", version="7.5", pseudo_dir=str(FIX))
    assert "8 x ecutwfc" not in messages(rep)    # 320 = 8 x 40
    rep, _, _ = check_input.run(FIX / "pw_si_scf.in", version="7.5", pseudo_dir=str(FIX / "missing"))
    assert "not found" in messages(rep, "FAIL")


def test_cli_json(capsys):
    code = check_input.main([str(FIX / "pw_si_scf.in"), "--version", "6.8", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["executable"] == "pw" and out["status"] in ("PASS", "WARN")


def test_unfilled_placeholders_reported_clearly(tmp_path):
    import check_input
    f = tmp_path / "t.in"
    f.write_text("&CONTROL\n  prefix = '{PREFIX}'  ! {not a placeholder in a comment}\n/\n"
                 "&SYSTEM\n  ibrav = 0, nat = {NAT}, ntyp = 1, ecutwfc = 30\n/\n")
    rep, _, _ = check_input.run(str(f), exe="pw", version="7.5")
    fails = [m for l, m in rep.items if l == "FAIL"]
    assert len(fails) == 1 and "{PREFIX}" in fails[0] and "{NAT}" in fails[0]
    assert "comment" not in fails[0]


def test_neb_images_parsed(tmp_path):
    import check_input
    from conftest import FIX
    rep, exe, _ = check_input.run(str(FIX / "neb_h2h.in"), version="7.5")
    assert exe == "neb" and rep.worst() != "FAIL", rep.text()
    bad = tmp_path / "neb_bad.in"
    bad.write_text((FIX / "neb_h2h.in").read_text().replace("H   1.55776 0.0 0.0\nEND_POSITIONS",
                                                            "END_POSITIONS"))
    rep, _, _ = check_input.run(str(bad), version="7.5")
    assert any("image 2" in m for l, m in rep.items if l == "FAIL"), rep.text()
