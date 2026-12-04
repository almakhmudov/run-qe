# SLURM scripts

Generate scripts instead of copying templates, so the checks run every time:

    python scripts/make_slurm.py --config config.yaml --job-name si_scf \
        -N 1 --ntasks-per-node 32 -t 02:00:00 --npool 4 --step pw.x:scf.in -o job.sh

The generated script: sets OpenMP variables from --cpus-per-task; exports ESPRESSO_PSEUDO and
ESPRESSO_TMPDIR when configured; runs each step with the configured launcher and QE parallel
flags; stops the chain if a step reports an unconverged SCF, an error block or no JOB DONE;
optionally traps USR1 (`--signal-minutes`) and writes prefix.EXIT so pw.x stops cleanly and
can be restarted with restart_mode='restart'. See references/slurm.md.
