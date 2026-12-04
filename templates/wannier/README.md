# Wannier interpolation of the Si valence and low conduction bands

Chain (same prefix and outdir everywhere):

1. `pw.x -input scf.in > scf.out`
2. `pw.x -input nscf.in > nscf.out`: full uniform grid, `nosym`/`noinv`, the explicit list
   must equal the `mp_grid` k-points of `si.win` (generate both with Wannier90's
   `utility/kmesh.pl 4 4 4` and `kmesh.pl 4 4 4 wannier`)
3. `wannier90.x -pp si` writes `si.nnkp`
4. `pw2wannier90.x -input si.pw2wan > pw2wan.out` writes `si.amn`, `si.mmn`, `si.eig`
5. `wannier90.x si` writes `si.wout` and, with `bands_plot`, `si_band.dat`

`scripts/make_slurm.py --step pw.x:scf.in --step pw.x:nscf.in --step wannier90pp:si.win
--step pw2wannier90.x:si.pw2wan --step wannier90.x:si.win` generates the job script.
