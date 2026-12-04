# SLURM and parallel execution (machine-agnostic)

Generate scripts with `scripts/make_slurm.py` (config file `config.example.yaml`). Never
hard-code partitions, accounts, QoS, module names or paths in the skill: ask the user or read
the config. Sources: slurm.schedmd.com (sbatch, srun, salloc, job arrays, multi-core support;
Slurm 26.11 docs) and the QE user and PW guides.

## Directives

| Directive | Meaning |
|---|---|
| `-N, --nodes=n` | number of nodes (min[-max]) |
| `-n, --ntasks=n` | MPI ranks in the allocation |
| `--ntasks-per-node=n` | ranks per node (with --nodes) |
| `-c, --cpus-per-task=n` | CPUs (OpenMP threads) per rank; sets `SLURM_CPUS_PER_TASK` |
| `--mem=size` / `--mem-per-cpu=size` | memory per node / per CPU (mutually exclusive); `--mem=0` all node memory |
| `-t, --time=hh:mm:ss` | wall limit; SIGTERM then SIGKILL at the limit |
| `-p, --partition`, `-A, --account`, `-q, --qos` | site-specific; ask |
| `-a, --array=1-20%4` | job array, at most 4 at once; `SLURM_ARRAY_TASK_ID` |
| `-d, --dependency=afterok:ID` | afterok (exit 0), afterany, afternotok, aftercorr, singleton; a failed dependency never runs |
| `--exclusive` | whole nodes; memory still only as requested, add `--mem=0` |
| `--hint=nomultithread` | one thread per physical core |
| `--signal=B:USR1@600` | signal the batch shell 600 s before the limit (used for a clean QE stop) |
| `-o, --output=%x_%j.out` | %j job id, %A array master, %a array index, %x job name |

## srun versus mpirun
- Inside an allocation, `srun` launches the ranks directly (PMI2/PMIx); `mpirun` from the MPI
  library also works through Slurm with most Open MPI/Intel MPI builds. Follow the site's advice.
- Slurm 22.05 made srun stop inheriting `--cpus-per-task`; 23.11 reverted it. Portable: export
  `SRUN_CPUS_PER_TASK=$SLURM_CPUS_PER_TASK` and pass `--cpus-per-task` to srun (the generated
  scripts do both).
- Binding: `srun --cpu-bind=cores` (task/affinity plugin); with threads, also
  `OMP_PLACES=cores`, `OMP_PROC_BIND=close`, `OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK`. QE cannot
  control placement; if performance is very poor, try `OMP_NUM_THREADS=1`.

## QE parallelisation levels (`-ni`, `-nk`, `-nb`, `-nt`, `-nd`)
- ranks = images x pools x (ranks per pool). `-nk` (pools) must divide the ranks; ideally the
  number of k-points is a multiple of the pools. Pools scale almost linearly with little
  communication, but do not distribute the charge density: memory per rank does not fall much.
- Ranks per pool (plane-wave/FFT parallelisation) should not exceed nr3 (the third FFT dimension,
  printed in the output); good values divide nr3; beyond about nr3/2 use task groups `-nt`.
- `-nd` (linear algebra, ScaLAPACK/ELPA) must be a square not larger than the ranks per pool;
  only useful with several hundred bands or more. Without ScaLAPACK the default is 1.
- `-nb` (band groups) helps hybrids. `-ni` for neb.x images and ph.x irreps/q-points.
- Since 7.1 pw.x picks -nk/-nt/-nd itself when none is given (not in 6.8).
- Quick rule: total ranks at most Nk x nr3; start with -nk = number of k-points divided by a
  small integer, check the timing report (cdiaghg large: more pools or -nd; fft_scatter large or
  poor scaling across nodes: fewer FFT ranks per pool).
- Not all codes accept all levels: ph.x (images, pools), projwfc.x (pools), pp.x, dos.x and
  pw2wannier90.x (6.8: plane waves only; 7.5: pools too, except with `wan_mode='library'` or
  Gamma tricks), q2r.x/matdyn.x/dynmat.x
  (serial), open_grid.x (one pool for spin-polarised runs).

## Memory
- pw.x prints "Estimated max dynamical RAM per process" and the total; read it from a short
  run (`nstep=0` or `electron_maxstep=1`) before a big job. Order of magnitude: wavefunctions
  M bands x N plane waves x k-points per pool (complex double); hybrids add about Nq x M x FFT
  grid. Pools multiply memory (each pool holds its own copy of the density and potentials).
- To reduce memory: fewer pools, more ranks per pool, `-nd` for large M, `diago_david_ndim=2` or
  `diagonalization='cg'`, smaller `mixing_ndim`, `disk_io='low'` (default for scf), fewer bands.

## Multi-step chains
- One job running the steps in order (make_slurm `--step` repeated) is simplest: same nodes,
  same scratch, and the script stops at the first failed step.
- Separate jobs with `--dependency=afterok:<id>` when steps need different resources (for
  example ph.x with images after a pw.x scf, then q2r.x/matdyn.x serial).
- Arrays for independent systems (`--array-file dirs.txt`, one working directory per line).
- Make every step restartable: check for its finished output (JOB DONE) and skip it; rename the
  output of a bad continuation so restart logic does not pick it up.
- Clean stops: `max_seconds` a few minutes below the wall time, or `--signal-minutes` in
  make_slurm (touches prefix.EXIT on USR1); then `restart_mode='restart'` with the same number of
  ranks and parallel layout. ph.x: `recover=.true.`.
- Scratch: `ESPRESSO_TMPDIR`/`outdir` on fast scratch; never shared by two running jobs with the
  same prefix. Copy what later steps need (save directory, data-file-schema.xml) before scratch
  is purged; wavefunctions can be several GB per system.
- Transfers between a laptop and a cluster: synchronise inputs one way and outputs the other way;
  never a whole-folder two-way sync (an upload can overwrite newer outputs while jobs still write
  into the replaced files). Cloud-sync folders can create conflict copies or empty folders: do not
  run in them.
