# Jobs: pp.x (densities, potentials, orbitals, STM, ELF) and average.x

Templates: `pp_rho.in`, `pp_potential.in`, `average.in`. pp.x reads the scf/nscf save directory
(same prefix/outdir) and works in two stages: `&INPUTPP` extracts a quantity to `filplot`; the
optional `&PLOT` writes it in a format (`iflag` 0 1D, 1 1D averaged, 2 2D plane, 3 3D, 4 2D
polar; `output_format` 6 Gaussian cube, 5 XSF, 3 XCrySDen 2D/3D).

| plot_num | quantity | notes |
|---|---|---|
| 0 | electron (pseudo-)density | `spin_component` 1/2 for up/down |
| 1 | total potential V_bare + V_H + V_xc | |
| 2 | local ionic potential | |
| 3 | local DOS at E_F | |
| 5 | STM image (Tersoff-Hamann) | `sample_bias` (Ry); run the scf/nscf with enough empty states and smearing |
| 6 | spin polarisation (rho_up - rho_down) | |
| 7 | |psi|^2 of selected states | `kpoint`, `kband` (ranges allowed); LSDA spin-down: k index N + j |
| 8 | electron localisation function | 6.8 ELF was wrong for spin-unpolarised cases (fixed in 7.0); not for noncollinear |
| 9 | density minus superposition of atomic densities | |
| 10 | integrated LDOS from emin to emax | |
| 11 | bare + Hartree potential | electrostatic potential for work functions; includes the dipole-correction sawtooth when the scf used `tefield`+`dipfield` |
| 17 | all-electron valence density (PAW) | |
| 21 | all-electron total density (PAW) | |

Hidden but read (both versions, not documented): `&PLOT` `direction`, `heightmin`,
`heightmax`, `isostm_flag`, `isovalue`; `&INPUTPP` `z`, `dz` (STM-related). 7.5 extends pp.x to
plot Hubbard projectors.

average.x: positional input (number of files; file name and weight per file; npt; direction;
window in bohr). Output `avg.dat`: coordinate, planar average, macroscopic average. Use the
macroscopic average with a window of one interlayer spacing to remove bulk oscillations.

ELF and other cubes: always state which spin channel and k-point/band you plotted; plotting only
the spin-up channel misses a spin-down LUMO.
