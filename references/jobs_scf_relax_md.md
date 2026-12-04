# Jobs: scf, relax, vc-relax, short MD (pw.x)

Templates: `templates/pw_scf.in`, `pw_relax.in`, `pw_vc-relax.in`, `pw_md.in`.
Chain: one pw.x run each. Check with `scripts/check_input.py`, run, then `scripts/parse_output.py`.

## scf
- Required: `&CONTROL`, `&SYSTEM` (ibrav, celldm(1) or A unless ibrav = 0 with CELL_PARAMETERS,
  nat, ntyp, ecutwfc), `&ELECTRONS`, ATOMIC_SPECIES, ATOMIC_POSITIONS (always give units),
  K_POINTS (without it QE uses one point).
- Set `prefix` and `outdir` explicitly; every later step (nscf, bands, ph.x, pp.x, projwfc.x,
  pw2wannier90.x, hp.x) must use the same pair. Never let two running jobs share them.
- Cutoffs: start from the pseudopotential library recommendation (SSSP `cutoff_wfc`/
  `cutoff_rho`, PseudoDojo hints in Hartree, PSlibrary header), take the maximum over elements,
  then converge on the quantity you report (energy differences, forces, stress, gaps), not on
  the total energy alone. Forces and stress usually need more than energies. NC: ecutrho =
  4 x ecutwfc (default); US/PAW: 8 to 12 x.
- k-points: converge per system. For a large supercell the total energy converges with few
  k-points; a much denser mesh is needed only for band edges, DOS and Fermi-surface quantities,
  and band extrema can lie off a coarse mesh (check before quoting a gap). Separate the
  "energy mesh" (scf) from the "DOS/gap mesh" (nscf). An n x n supercell with an m x m mesh
  samples like the primitive cell with an nm x nm mesh: test convergence on the small cell.
- Occupations: `fixed` for insulators (closed shell); `smearing` with small `degauss` for metals
  and small-gap systems (`mv` or `gaussian`; `mp` needs care). Always look at the smearing
  contribution (-TS) and at fractional occupations: fractional occupations in a supposedly
  closed-shell insulator mean the state is not what you assumed.
- `conv_thr`: scale with system size (an energy per cell): tighter for forces and phonons.
- Output: `!    total energy` (Ry), Fermi energy or HOMO/LUMO, forces with `tprnfor`, stress
  with `tstress`. For spin-polarised runs the single "highest occupied, lowest unoccupied
  level" line mixes spin channels: read gaps per spin channel from the eigenvalues.

## relax and vc-relax
- Need an `&IONS` namelist (may be empty); vc-relax also `&CELL`.
- Thresholds: `etot_conv_thr` (Ry) and `forc_conv_thr` (Ry/bohr); keep `conv_thr` well below
  what the forces need, otherwise BFGS sees noise ("bfgs failed" in 7.5, "history already reset"
  in both).
- Two-stage strategy for large systems: coarse k-mesh to about 1e-3 Ry/bohr, then the production
  mesh from that geometry. Energies from the two stages are not comparable.
- Budget `nstep` and wall time; use `max_seconds` a little below the wall time so pw.x stops
  cleanly, then continue from the last positions. Fixed atoms: append `0 0 0` flags to
  ATOMIC_POSITIONS rows.
- After the run, check the chemistry, not only "bfgs converged": adsorbates migrate to other
  sites, bonds break or form; a run can answer a different question from the one you asked.
- vc-relax: the basis is fixed by the starting cell, so raise ecutwfc/ecutrho (Pulay stress) and
  run a final scf in the relaxed cell (QE does this automatically at the end since 4.3.1, and you
  must do it anyway before ph.x: "The phonon code is not working after vc-relax"). For slabs use
  `cell_dofree = '2Dxy'`. 7.5 adds `cell_dofree` values `'a'`, `'b'`, `'c'`, `'fixa'`, `'fixb'`,
  `'fixc'`. `cell_factor` if the cell grows a lot.
- Hybrid relaxations need NC pseudopotentials (no US/PAW forces with EXX) and no pools for stress.

## short MD
- `calculation = 'md'` (Verlet), `dt` in Rydberg atomic units (20 is about 0.97 fs), `nstep`,
  `&IONS ion_temperature` (`rescaling`, `berendsen`, `andersen`, `svr`, `initial`; 7.5 also
  `nose` with Nose-Hoover chains and velocity-Verlet). `nosym = .true.` is usually wise.
- For anything beyond a few hundred steps use ASE with an MLIP or CP; QE pw.x MD restarts the
  electronic problem every step from extrapolated wavefunctions.
