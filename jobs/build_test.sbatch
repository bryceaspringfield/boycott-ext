#!/bin/bash
#SBATCH -J boycott_test
#SBATCH -c 2
#SBATCH --mem=4G
#SBATCH -t 20
#SBATCH -o /home/baspring/projects/independent/boycott_ext/jobs/logs/test_%j.out
# Rebuilds the four packages from the current lists and runs the browser tests once; writes jobs/logs/test_last.tsv.
#   bash ~/.claude/skills/efficiency/autosub.sh jobs/build_test.sbatch
R=/home/baspring/projects/independent/boycott_ext
PY=/home/baspring/.conda/envs/browser/bin/python3
cd $R && $PY -I build.py && $PY -I tests/test_ext.py $R/.temp/test_out > $R/jobs/logs/test_last.tsv 2>&1; echo "exit $?"; tail -1 $R/jobs/logs/test_last.tsv
