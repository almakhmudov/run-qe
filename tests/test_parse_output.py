import json

import parse_output
from conftest import FIX


def test_scf_benchmark():
    res, rep = parse_output.analyse(FIX / "qe_testsuite_pw_scf.out")
    assert res["program"] == "PWSCF" and res["version"] == "6.1"
    assert abs(res["final_energy_ry"] - (-15.79449593)) < 1e-8
    assert res["scf_iterations"] == [5]
    assert res["pressure_kbar"] == -30.30
    assert res["homo_ev"] == 5.5371
    assert res["job_done"] and rep.worst() != "FAIL"


def test_relax_benchmark():
    res, rep = parse_output.analyse(FIX / "qe_testsuite_pw_relax.out")
    rel = res["relaxation"]
    assert rel["converged"] and rel["final_coordinates"]
    assert res["max_force_ry_bohr"] < 1e-3
    assert len(res["energies_ry"]) == res["scf_cycles"]
    assert any("negative rho" in w for w in res["warnings"])


def test_hybrid_scf_reports_exx():
    res, rep = parse_output.analyse(FIX / "qe_testsuite_pw_pbe0_scf.out")
    assert res["version"] == "7.0"
    assert res["exx_q_mesh"] == [2, 2, 2]
    assert len(res["dexx"]) >= 2 and res["dexx"][-1] < 1e-8


def test_not_converged_is_fail():
    res, rep = parse_output.analyse(FIX / "synthetic_pw_scf_not_converged.out")
    assert res["scf_not_converged"] == 1
    assert rep.worst() == "FAIL" and rep.exit_code() == 1


def test_error_block():
    res, rep = parse_output.analyse(FIX / "synthetic_pw_cholesky_error.out")
    assert res["error"] == {"routine": "cdiaghg", "code": 12,
                            "message": "S matrix not positive definite"}
    assert "cholesky" in " ".join(m for _, m in rep.items)
    assert not res["job_done"]


def test_phonon_gamma():
    res, rep = parse_output.analyse(FIX / "qe_testsuite_ph_si_gamma.out")
    assert res["program"] == "PHONON"
    assert len(res["q_points"]) == 1 and len(res["q_points"][0]["freq_cm1"]) == 6
    assert max(res["q_points"][0]["freq_cm1"]) > 400


def test_cli_brief_and_json(capsys):
    code = parse_output.main([str(FIX / "qe_testsuite_pw_scf.out"), "--json"])
    d = json.loads(capsys.readouterr().out)
    assert code == 0 and d["status"] in ("PASS", "WARN")
    code = parse_output.main([str(FIX / "synthetic_pw_scf_not_converged.out"), "--brief"])
    assert code == 1


def test_ethr_message_is_info_not_warn():
    _, rep = parse_output.analyse(FIX / "qe_testsuite_pw_scf.out")
    assert not any(l == "WARN" and "ethr" in m for l, m in rep.items)
    assert any(l == "INFO" and "ethr" in m for l, m in rep.items)
