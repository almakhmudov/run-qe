# Jobs: spin-polarised, noncollinear and spin-orbit (pw.x)

Templates: `pw_spin.in`, `pw_soc.in`.

Collinear (`nspin = 2`)
- Give `starting_magnetization(i)` (between -1 and 1, per species) for at least one species, or
  `tot_magnetization`, otherwise pw.x stops ("some starting_magnetization MUST be set").
  Antiferromagnets: two species labels (Fe1, Fe2) with opposite signs.
- `tot_magnetization` fixes the moment (two Fermi energies are printed). With fixed occupations
  it is required and must be an integer. 6.8 accepts only positive values; 7.5 accepts negative.
- A fixed moment is not a determination of the spin state: scan the plausible moments plus one
  unconstrained run (on a coarse mesh, with two smearing widths), and re-relax competing states.
  A given moment can have several SCF solutions: check absolute magnetisation and energy, and
  seed the intended one with `starting_magnetization` on specific atoms.
- Restarts can land in a different electronic state: compare energy and moments before and after.
- Gaps: per spin channel (see `jobs_scf_relax_md.md`). M = 0 solutions of open-shell systems may
  be broken-symmetry states with fractional occupations; report them as such.
- Spin-state ordering can change between functionals (PBE versus hybrid): run each candidate
  state at the final level.

Noncollinear and SOC
- `noncolin = .true.` (do not set nspin = 2), `angle1`/`angle2` per species for the moment
  direction; `lspinorb = .true.` adds spin-orbit and needs fully relativistic pseudopotentials
  (`rel-` in PSlibrary names, `_FR` in SG15/PseudoDojo FR sets; `pp_info.py` prints FR/SR).
  Scalar-relativistic PPs in an SOC run are allowed for some species (SOC is then neglected
  there); FR PPs without `lspinorb` are averaged to scalar.
- Not allowed: `gamma_only` (K_POINTS gamma) with noncolin; noncollinear hybrid with USPP;
  noncollinear meta-GGA; vdW-DF with noncollinear spin.
- `constrained_magnetization` and `lambda` keep moments along a direction; note that the meaning of
  `lambda` for 'atomic' and 'atomic direction' changed in 7.4.
