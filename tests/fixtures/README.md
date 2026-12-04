# Test fixtures

| File | Origin |
|---|---|
| `qe_testsuite_pw_scf.out` | QE 7.5 `test-suite/pw_scf/benchmark.out.git.inp=scf.in` (GPL, Quantum ESPRESSO Foundation), unmodified |
| `qe_testsuite_pw_relax.out` | QE 7.5 `test-suite/pw_relax/benchmark.out.git.inp=relax.in`, unmodified |
| `qe_testsuite_ph_si_gamma.out` | QE 7.5 `test-suite/ph_base/benchmark.out.git.inp=si.phG.in.args=2`, unmodified |
| `qe_testsuite_pw_pbe0_scf.out` | QE 7.5 `test-suite/pw_workflow_exx_nscf/benchmark.out.git.inp=ncpp-k-1.in.args=1`, unmodified |
| `synthetic_pw_scf_not_converged.out` | made from `qe_testsuite_pw_scf.out` by replacing the end with a "convergence NOT achieved" block |
| `synthetic_pw_cholesky_error.out` | made from `qe_testsuite_pw_scf.out` by cutting it after the first iteration and adding a QE error block |
| `neb_h2h.in` | adapted from QE `NEB/examples/neb1.in` (H2 + H; GPL), shortened |
| other `*.in`, `*.UPF`, `mini_INPUT_TEST.def` | written for these tests; the UPF files contain headers only (no real pseudopotential data) |
