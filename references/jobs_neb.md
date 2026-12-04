# Jobs: NEB (neb.x)

Template: `neb.in`. neb.x reads one file with blocks: `BEGIN` / `BEGIN_PATH_INPUT` (`&PATH`) /
`BEGIN_ENGINE_INPUT` (a pw.x input whose positions are given in `BEGIN_POSITIONS` with
`FIRST_IMAGE`, optional `INTERMEDIATE_IMAGE`s and `LAST_IMAGE`) / `END`.

- Relax both end points first with the same settings; keep the atom order identical in every
  image; avoid periodic jumps between images (wrap consistently).
- `num_of_images` 5 to 9 for simple paths; `opt_scheme='broyden'`; switch on the climbing image
  (`CI_scheme='auto'`) to get the saddle point; `path_thr` in eV/A.
- Parallelise over images with `-ni` (ranks divisible by the number of images); a restart uses
  `restart_mode='restart'` in `&PATH` with the same layout.
- Outputs: `prefix.dat` (energies along the path), `prefix.int` (interpolated), `prefix.path`,
  `prefix.xyz`/`.axsf`. Check that the climbing image converged and that the highest image is not
  an end point.
- 7.1 could not read the HUBBARD card in neb.x (fixed in 7.2). Hidden `&PATH` variables read by
  the code but undocumented: `fixed_tan`, `fcp_*` (both versions).
- `scripts/check_input.py` checks `&PATH` and the embedded pw.x input.
