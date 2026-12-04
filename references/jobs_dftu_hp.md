# Jobs: DFT+U (+V) and Hubbard parameters from linear response (hp.x)

Templates: `pw_dftu_7x.in` (QE >= 7.1), `pw_dftu_68.in` (QE 6.x), `hp.in`.

Syntax by version
- QE 7.1 and later: HUBBARD card after the other cards:
  ```
  HUBBARD (ortho-atomic)        ! atomic | ortho-atomic | norm-atomic | wf | pseudo
  U Mn1-3d 4.0                  ! eV
  J0 Mn1-3d 0.5                 ! optional (Himmetoglu)
  V Mn1-3d O-2p 1 3 0.5         ! inter-site, atom indices I J
  ```
  The manifold (3d, 2p, 4f) must be given; initial occupations come from the PP, override with
  `Hubbard_occ(ityp,i)`. No `lda_plus_u` needed. The old keywords stop pw.x (see
  `version_differences.md`). 7.3 adds noncollinear DFT+U+V (Dudarev); 7.5 adds orbital-resolved
  U and Wannier-function (`wf`) projectors.
- QE 6.x: `lda_plus_u=.true.`, `lda_plus_u_kind` (0 simplified/Dudarev, 1 with J, 2 U+V),
  `Hubbard_U(i)` in eV by species index, `U_projection_type`. Manifolds were hard-coded.
- Projectors need pseudo-atomic wavefunctions in the PPs (`pp_info.py`). `ortho-atomic` avoids
  double counting in overlap regions and is generally preferred; forces/stress with
  ortho-atomic exist in recent versions; check your version's docs.

hp.x (linear-response U, Cococcioni and de Gironcoli; DFPT implementation by Timrov et al.)
1. scf with the HUBBARD card (or 6.x keywords) and a small or zero U on the Hubbard sites.
2. `hp.x -input hp.in` with the same prefix/outdir; q-mesh `nq1-3` must be compatible with the
   k-mesh; converge it. Output `{prefix}.Hubbard_parameters.dat`; 7.x also writes `HUBBARD.dat`, a ready HUBBARD
   card block.
3. Self-consistent U: rerun scf with the new U (and relax), then hp.x again until U stops
   changing.
- Large jobs can be split per perturbed atom (`perturb_only_atom(i)`) and collected with
  `compute_hp = .true.`.
- 7.5 fixed a bug in hp.x for magnetic noncollinear cases with symmetry.
- Phonons with U: only `atomic` projectors and Dudarev (see `jobs_phonons.md`).
