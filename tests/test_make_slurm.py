import subprocess

import pytest

import make_slurm
from conftest import FIX, ROOT

CFG = ROOT / "config.example.yaml"


def gen(args, capsys):
    code = make_slurm.main(args)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_basic_script(capsys, tmp_path):
    code, script, err = gen(["--config", str(CFG), "-p", "cpu", "-A", "acc", "--npool", "4",
                             "--step", "pw.x:scf.in", "--step", "projwfc.x:projwfc.in"], capsys)
    assert code == 0
    assert "#SBATCH --partition=cpu" in script and "#SBATCH --account=acc" in script
    assert '"$QE_BIN/pw.x" -nk 4 -input scf.in > scf.out' in script
    assert "projwfc.x\" -nk 4 -input projwfc.in" in script
    assert "check_step scf.out 1" in script
    assert "module load quantum-espresso/7.5" in script
    f = tmp_path / "job.sh"
    f.write_text(script)
    assert subprocess.run(["bash", "-n", str(f)]).returncode == 0


def test_no_hardcoded_site_values(capsys):
    code, script, err = gen(["--step", "pw.x:scf.in", "-n", "4", "-t", "1:00:00"], capsys)
    assert code == 0
    assert "--partition" not in script and "--account" not in script
    assert "WARN no partition" in err


def test_rank_validation(capsys):
    code, _, err = gen(["--local", "-n", "4", "--npool", "3", "--step", "pw.x:scf.in"], capsys)
    assert code == 1 and "not divisible" in err
    code, _, err = gen(["--local", "-n", "16", "--ndiag", "8", "--step", "pw.x:scf.in"], capsys)
    assert code == 1 and "not a square" in err


def test_wannier_chain_serial_w90(capsys):
    code, script, _ = gen(["--config", str(CFG), "-p", "x", "-A", "y",
                           "--step", "pw.x:scf.in", "--step", "pw.x:nscf.in",
                           "--step", "wannier90pp:si.win", "--step", "pw2wannier90.x:si.pw2wan",
                           "--step", "wannier90.x:si.win"], capsys)
    assert code == 0
    assert 'srun -n 1 "${W90_BIN:-$QE_BIN}/wannier90.x" -pp si' in script
    assert "si.pw2wan.out" in script and "si.w90.log" in script


def test_local_mpirun_and_array(capsys, tmp_path):
    dirs = tmp_path / "dirs.txt"
    dirs.write_text("a\nb\nc\n")
    code, script, _ = gen(["--config", str(CFG), "-p", "x", "-A", "y", "--array-file", str(dirs),
                           "--step", "pw.x:scf.in"], capsys)
    assert "#SBATCH --array=1-3%4" in script and "SLURM_ARRAY_TASK_ID" in script
    code, script, _ = gen(["--local", "-n", "4", "--launcher", "mpirun", "--step", "pw.x:scf.in"],
                          capsys)
    assert code == 0 and "mpirun -np 4" in script and "#SBATCH" not in script


def test_clean_stop_trap(capsys, tmp_path):
    code, script, _ = gen(["--config", str(CFG), "-p", "x", "-A", "y", "--step", "pw.x:scf.in"],
                          capsys)
    assert "--signal=B:USR1@600" in script and "trap request_clean_stop USR1" in script
    fn = script.split("request_clean_stop() {")[1].split("\n}\n")[0]
    (tmp_path / "scf.in").write_text("&control\n  prefix = 'si'\n/\n")
    r = subprocess.run(["bash", "-c", "request_clean_stop() {" + fn + "\n}\nrequest_clean_stop"],
                       cwd=tmp_path, capture_output=True, text=True)
    assert (tmp_path / "si.EXIT").exists(), r.stderr


def test_malformed_step_is_rejected():
    import make_slurm
    import pytest
    for bad in ("wannier90.x:-pp si", "pw.x:scf in", "pw.x:scf.in:out;rm"):
        with pytest.raises(ValueError):
            make_slurm.parse_step(bad)
    assert make_slurm.parse_step("pw.x:run/scf.in")["output"] == "run/scf.out"
