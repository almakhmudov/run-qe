# Templates

Minimal, working-style inputs for the typical jobs. They were written for run-qe (not copied
from QE) and use bulk silicon or clearly marked placeholders (`{...}`). Replace the
placeholders, then run `scripts/check_input.py <file> --version 6.8|7.5` (to check a template
before filling it, add `--allow-placeholders`). Settings such as
cutoffs, k-meshes, smearing and thresholds are starting points, not converged values.

| File | Job | Versions |
|---|---|---|
| `pw_scf.in` | scf | both |
| `pw_relax.in`, `pw_vc-relax.in` | relaxation | both |
| `pw_md.in` | short Born-Oppenheimer MD | both |
| `pw_nscf.in`, `pw_bands.in`, `bands.in`, `dos.in`, `projwfc.in` | nscf, band path, DOS, PDOS | both |
| `pw_spin.in`, `pw_soc.in` | collinear spin, noncollinear + SOC | both |
| `pw_dftu_7x.in` / `pw_dftu_68.in` | DFT+U | 7.x / 6.x |
| `hp.in` | Hubbard U from linear response | both |
| `pw_hse.in` | HSE06 scf | both |
| `pw_vdw_d3.in` | Grimme D3 | both |
| `pw_slab_dipole.in`, `pw_slab_charged_2d.in` | slab with dipole correction; charged slab with 2D cut-off | both |
| `pp_rho.in`, `pp_potential.in`, `average.in` | density cube, electrostatic potential, planar average | both |
| `ph_gamma.in`, `ph_disp.in`, `q2r.in`, `matdyn_disp.in`, `dynmat.in` | phonons | both |
| `neb.in` | NEB | both |
| `wannier/` | scf, nscf, .win, pw2wannier90 for Wannier interpolation of Si bands | both |
| `slurm/` | how to generate job scripts (`scripts/make_slurm.py`) | |
