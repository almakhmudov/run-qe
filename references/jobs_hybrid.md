# Jobs: hybrid functionals (EXX, ACE, HSE06, PBE0)

Template: `pw_hse.in`. Sources: INPUT_PW (7.5), PW/src/setup.f90 and exx*.f90 (6.8, 7.5), QE
EXX example README, and lessons from a production campaign (generalised).

Set-up
- `input_dft = 'hse'` (HSE06: exx_fraction 0.25, screening_parameter 0.106), `'pbe0'`,
  `'b3lyp'`, `'gaupbe'`, vdW-DF hybrids (7.0+). There are no hybrid pseudopotentials: use PBE
  PPs for HSE/PBE0, BLYP PPs for B3LYP.
- `ace = .true.` (default) is much faster. The run does a normal scf first, then outer EXX
  loops with a fixed Fock operator until `dexx` (printed "est. exchange err") is small. Check the
  final dexx; open-shell systems need noticeably more outer loops.
- `nqx1-3`: Fock q-mesh; defaults to the k-mesh in recent versions (1,1,1 in very old ones).
  Must be compatible with the k-mesh, otherwise pw.x changes it and prints
  "EXX: WARNING: q-point mesh has been updated!": grep for it and for the "EXX: q-point mesh"
  line. Converge the q-mesh for total energies separately from gaps: a reduced q-mesh can give
  good gaps but absolute energies off by much more.
- `ecutfock` (default ecutrho): lowering it (towards about 2 x ecutwfc with NC PPs) can save
  much time with little effect; test it. Not implemented for US/PAW (ignored) or stress.
- Divergence: `exxdiv_treatment = 'gygi-baldereschi'` with `x_gamma_extrapolation = .true.`
  (defaults) for most cells. `vcut_ws`/`vcut_spherical` stop for non-orthogonal cells
  (hexagonal, fcc primitive) in 6.8 and 7.5. `'none'` and no extrapolation for GAU-PBE.
- Pseudopotentials: NC gives forces, stress and reduced ecutfock; US/PAW gives energies only
  ("forces for hybrid functionals + US/PAW not implemented"), no noncollinear hybrid with USPP.
  Nonlinear core correction is flagged by pw.x as "not consistent with hybrid XC" (a warning).
- Parallelisation: band groups `-nb` are aimed at hybrids; pools need at least one k-point
  each; no stress with pools.
- Cost: an order of magnitude or more above GGA; scales roughly with bands x q-points x FFTs.
  Pilot on the smallest relevant systems at two meshes, measure time and memory, extrapolate.

Workflow advice (general lessons)
- A common route: relax at GGA(+vdW), then hybrid single points; report residual forces of the
  hybrid on the GGA geometry and say the geometry is GGA.
- Detailed energy terms are not printed for hybrid runs; read them from
  `outdir/prefix.save/data-file-schema.xml`. Keep that XML with the output.
- Grimme D3 with `input_dft='hse'`: QE uses the HSE06 D3 parameters; the D3 energy is included
  but not printed in hybrid output (verify with a run without `vdw_corr` if it matters).
- Validate hybrid total energies, not just gaps: size consistency (n x n supercell against
  n^2 x primitive at equivalent k/q sampling), symmetry consistency (same input with and without
  `nosym`, difference at the 1e-6 Ry level), and layer additivity where it applies. A correct gap
  or Fock energy does not prove the total energy right. If a check fails, localise it term by term
  (scf-stage energy, Fock energy, band energy, XML breakdown).
- Spin states: run every candidate state at the hybrid level.
- Restarts can fall into a different state; compare energies and moments.

Band structures and DOS with hybrids
- 6.8: no nscf/bands with hybrids (setup.f90 stops). 7.x: nscf/bands accepted (ACE read from
  file); the user guide still calls it not implemented, so validate against scf eigenvalues.
- Robust route in both: Wannier interpolation from a uniform-mesh hybrid scf (`wannier.md`):
  scf, then `open_grid.x` (unfolds the IBZ wavefunctions to the full grid; not for gamma-only;
  one pool for spin-polarised runs; memory-hungry) or an scf directly on the full grid with
  nosym/noinv, then pw2wannier90.x and wannier90.x. Validate the route at GGA against direct
  pw.x bands first.
- Zero-weight k-points added to the scf list are reported not to work for hybrid bands.
