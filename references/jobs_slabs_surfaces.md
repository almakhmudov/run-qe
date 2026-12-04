# Jobs: slabs, 2D materials, charged systems, work function

Templates: `pw_slab_dipole.in`, `pw_slab_charged_2d.in`, `pp_potential.in`, `average.in`.

Geometry
- Put z (the third lattice vector) along the surface normal; `K_POINTS` with 1 along z.
- Vacuum: converge it (energies, gaps, work function). Nearly-free-electron vacuum states can
  form the conduction-band minimum of 2D sheets, and their energy depends on the vacuum width:
  gaps from cells of different heights are then not comparable.
- `mixing_mode = 'local-TF'` and a smaller `mixing_beta` help SCF in slabs.
- Relax with `cell_dofree='2Dxy'` if the cell must change in-plane only.

Neutral asymmetric (polar) slabs: dipole correction
- `tefield=.true.`, `dipfield=.true.`, `edir=3`, `emaxpos` and `eopreg` placing the sawtooth in
  the vacuum, `eamp=0`. Keep atoms several angstrom away from the dipole layer.
- Without it, results drift with cell height and a spurious field can even stabilise a wrong
  (charge-transfer) state. With it the results are stable and the vacuum can often be reduced.
- The two faces have different vacuum levels; there is no single vacuum reference. Quote levels
  per face or relative to the highest occupied level.
- `pp.x plot_num=11` (bare + Hartree potential) adds the dipole-correction sawtooth when the scf
  used `tefield` and `dipfield` (`PP/src/punch_plot.f90`, 6.8 and 7.5; the settings are read back
  from the save directory). The vacuum should then be flat on each side, with a step between the
  two plateaus equal to 4 pi D / A for the printed dipole. A sloped vacuum means the correction
  was not active (or `emaxpos`/`eopreg` put the sawtooth inside the slab): check before quoting
  vacuum levels.

Charged slabs and 2D sheets
- A charged periodic cell (`tot_charge`) with a uniform background converges slowly with cell
  height, for energies and for gaps.
- `assume_isolated='2D'` (2D Coulomb cut-off; z out of plane) removes the dependence: test two
  cell heights and require identical results. It needs enough vacuum (it can misbehave if the
  cell is short relative to the slab). Works with hybrids. In 7.3.1 a bug with Gamma tricks was
  fixed (affects all earlier versions; ESM forces with Gamma tricks too): avoid `K_POINTS gamma`
  with '2D' or ESM in 6.8.
- Alternative: ESM (`assume_isolated='esm'`, `esm_bc='bc1'` vacuum-slab-vacuum, `'bc2'`
  metal-slab-metal, `'bc3'` vacuum-slab-metal; `esm_w`, `esm_efield`); `lgcscf` for constant
  potential (7.x). Field-effect set-ups: `gate`, `zgate`, `relaxz`, `block`.
- Geometries relaxed with a different electrostatic treatment are not minima of the new one:
  relax under the final Hamiltonian or report the residual forces.
- A charged slab has no vacuum level; align levels to the system's own highest occupied level.
- The dipole correction together with a net charge is generally not meaningful; use '2D' or ESM.
- Isolated molecules and clusters: `assume_isolated='mt'` (Martyna-Tuckerman, cell at least twice
  the molecule size) or `'mp'` (Makov-Payne, cubic cells only). Polar molecular references in a
  box can depend on orientation: test it.

Work function
1. scf (with dipole correction for asymmetric slabs).
2. `pp.x` with `plot_num=11` to `filplot`.
3. `average.x < average.in` (planar and macroscopic average along z; positional input, see
   `templates/average.in.README`), output `avg.dat` in Ry and bohr.
4. Work function = vacuum plateau minus Fermi energy (or minus the valence-band maximum for
   insulators, then it is an ionisation potential). Convert Ry to eV (13.6057).
