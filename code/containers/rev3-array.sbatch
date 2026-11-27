#!/bin/bash
#SBATCH --partition=l40s
#SBATCH -w gpu06
#SBATCH --no-requeue
#SBATCH -c 1
# One simulation per job at very low priority. Preemption is off on this cluster, so a CPU
# only reaches other users when a job ends: short jobs + nice is what makes the booking yield.
: "${CAMPAIGN:?}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
[ -n "$(ls -A "$CAMPAIGN/01_params" 2>/dev/null | head -1)" ] || { echo "queue empty"; exit 0; }
sleep $(( RANDOM % 10 ))
apptainer exec --env-file "$CAMPAIGN/run.env" --bind "$HOME/duilio/code_rev3:/opt/duilio" \
  --env OMP_NUM_THREADS=1,OPENBLAS_NUM_THREADS=1,MKL_NUM_THREADS=1,NUMEXPR_NUM_THREADS=1,VECLIB_MAXIMUM_THREADS=1,WORKER_MAX_RUNS=1 \
  "$HOME/duilio/duilio-base.sif" python -m simulation_worker.SimulationWorker --workers 1
