# run-qe learnings

Dated, concrete entries: symptom, QE version, cause, fix. Appended by
`scripts/record_learning.py` (newest at the bottom). Durable, general fixes are promoted into
`SKILL.md` (Gotchas) or the references. Never record unpublished results, host names, user
names or paths.

### 2026-12-04: UPF v2 `has_wfc` is not about PP_CHI
QE: all. Symptom: a header check based on `has_wfc="F"` claimed that PPs had no atomic
wavefunctions although projwfc.x worked with them. Fix: `has_wfc` refers to all-electron (PAW
reconstruction) wavefunctions; use `number_of_wfc` (UPF v2) or the presence of PP_CHI blocks.
`pp_info.py` does this.

### 2026-12-04: ASE silently drops unknown keywords
ASE 3.29. Symptom: a keyword passed through ase-cli-tools `--input` (or a flat `input_data` dict)
had no effect. Cause: `Namelist.to_nested(warn=False)` drops flat keys that are not in ASE's key
list, without a warning (a misspelt key vanishes). Fix: inspect `espresso.pwi` with
`check_input.py`; for keys ASE does not know, pass a nested dict with the namelist name.

### 2026-12-04: hybrid band structures differ by version
QE 6.8 stops on `calculation='nscf'`/`'bands'` with hybrids (setup.f90); 7.0 and later accept it
(ACE read from the save directory). Use Wannier interpolation when results must agree across
versions, and validate any hybrid nscf against scf eigenvalues.

### 2026-12-04: nscf "too many bands are not converged"
QE 6.8 and 7.5. Symptom: nscf/bands runs stopped in c_bands. Cause: a very tight `conv_thr` copied
from the scf sets a very tight diagonalisation threshold; many empty bands make it worse. Fix:
`conv_thr` about 1e-6 to 1e-8 for non-scf steps and only the bands needed.

### 2026-12-04: cholesky failure on a tiny cell with many ranks
QE 6.8. Symptom: "problems computing cholesky" (cdiaghg) for a small cell run on many MPI ranks
without pools. Fix: use k-point pools (`-nk`) or fewer ranks; `diagonalization='cg'` as a
fallback.
