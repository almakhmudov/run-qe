# Jobs: dispersion corrections

Template: `pw_vdw_d3.in`.

| Method | Input | Notes |
|---|---|---|
| Grimme D2 | `vdw_corr='grimme-d2'` (aliases 'dft-d') | `london_s6`, `london_rcut`, `london_c6(i)`, `london_rvdw(i)` |
| Grimme D3 zero damping | `vdw_corr='grimme-d3'`, `dftd3_version=3` (default) | `dftd3_threebody = .true.` by default (three-body term on) |
| Grimme D3(BJ) | `dftd3_version=4` (5, 6: modified zero/BJ) | parameters chosen from the functional; HSE maps to the HSE06 set |
| Tkatchenko-Scheffler | `vdw_corr='ts'` | NC only ("not implemented with USPP/PAW"); not with ph.x |
| MBD | 6.8 `'many-body dispersion'`; 7.5 `'mbd'` | |
| XDM | `vdw_corr='xdm'`, `xdm_a1`, `xdm_a2` | not noncollinear (7.5 check) |
| vdW-DF family, rVV10 | `input_dft='vdw-df'`, `'vdw-df2'`, `'vdw-df-cx'`, `'vdw-df2-b86r'`, `'rvv10'` | non-local functionals; obsolete labels are refused with a message naming the new one; not noncollinear |

- Only one correction at a time ("must choose a unique vdW correction").
- Apply the same correction to every system and reference in an energy difference; report the
  dispersion share of weak binding energies, which can be large.
- ph.x: D3 is refused in 6.8 and allowed in 7.5; TS and meta-GGA are refused in both.
- The D3 implementation is the `dft-d3/` library bundled with QE (MPI and GPU since 7.0; a Ba
  parameter bug was fixed in 7.2).
