# Jobs: phonons (ph.x, q2r.x, matdyn.x, dynmat.x)

Templates: `ph_gamma.in`, `ph_disp.in`, `q2r.in`, `matdyn_disp.in`, `dynmat.in`.

Chains (same prefix/outdir as the scf)
- Gamma, IR and Raman: scf (tight `conv_thr`), `ph.x` with `epsil=.true.` (insulators;
  dielectric tensor and Born charges) and optionally `lraman=.true.`, then `dynmat.x` with
  `asr` to impose the acoustic sum rule, get LO-TO splitting, IR and Raman intensities.
- Dispersion: scf, `ph.x` with `ldisp=.true.` and `nq1-3` (the scf k-mesh must be commensurate),
  then `q2r.x` (real-space force constants, `zasr`), then `matdyn.x` with `asr` and a q-path
  (`q_in_band_form`) or a grid (`dos=.true.` for the phonon DOS).
- ph.x input starts with a title line; without `ldisp` the q-point follows the namelist.
- Do not start from a vc-relax output; rerun scf in the relaxed cell. Do not use
  `K_POINTS gamma` (Gamma tricks) for the scf.

Accuracy
- Use tight `conv_thr` (scf) and `tr2_ph` (1e-14 to 1e-18); converge ecutwfc/ecutrho (US/PAW),
  k-points and smearing. Small imaginary acoustic frequencies at Gamma (up to about 10 cm-1,
  sometimes more) are ASR violations: apply asr in dynmat.x/matdyn.x. Larger negative frequencies
  mean an unconverged calculation or a real instability.
- "Wrong degeneracy" or symmetry errors: atoms close to, but not exactly on, symmetric positions;
  symmetrise the structure.

What is supported (from `PHonon/PH/phq_readin.f90`, 6.8 and 7.5)
| Feature | Status |
|---|---|
| NC, US, PAW | supported for phonons |
| Raman (`lraman`), electro-optic (`elop`) | NC only, insulators, not noncollinear |
| hybrids, meta-GGA, TS-vdW | not available |
| Grimme D3 | refused in 6.8, allowed in 7.5 |
| DFPT+U | `atomic` projectors and Dudarev only; no electron-phonon or Raman with U; 7.5: no two Hubbard channels per type, no noncollinear magnetism with U |
| noncollinear magnetic | supported (Urru, Dal Corso), but not with PAW |
| electron-phonon (`electron_phonon`) | metals only; broken in 6.8 for noncollinear/SOC; disabled for magnetic SOC; no images |
| `lmultipole` (7.5) | NC, no magnetisation, insulators only |
| after vc-relax, constrained magnetisation, two Fermi energies with metals, `tqr` | not available |

Parallelisation and splitting
- ph.x supports images (`-ni`, over irreducible representations and q-points), pools and plane
  waves. After an image run, rerun ph.x on the same outdir with `recover=.true.` and no `-ni`
  to collect the dynamical matrices. pw.x must have been run with the same pools and without
  images.
- Split by hand with `start_q/last_q` and `start_irr/last_irr` (GRID examples). Partial results
  computed on different machines can only be combined if the displacement patterns agree.
- Restart: `recover=.true.` after a clean stop (`max_seconds`). "cannot recover": delete the
  recover files under `outdir/_ph0` and restart.

ASE: `ase.io.espresso.write_espresso_ph` / `read_espresso_ph` write ph.x inputs and read q-points,
frequencies, modes, dielectric tensor and Born charges (including incomplete runs).
