#!/bin/bash
#SBATCH -J boycott_test
#SBATCH -c 2
#SBATCH --mem=4G
#SBATCH -t 20
#SBATCH -o /home/baspring/projects/independent/boycott_ext/99_overall/output/logs/test_%j.out
# Rebuilds the four packages from the current lists and runs the browser tests once; writes 99_overall/output/logs/test_last.tsv.
#   bash ~/.claude/skills/efficiency/autosub.sh 99_overall/code/build_test.sbatch
R=/home/baspring/projects/independent/boycott_ext
PY=/home/baspring/.conda/envs/browser/bin/python3
cd $R && $PY -I 20_extension/code/build.py && $PY -I 20_extension/code/test_ext.py $R/20_extension/.temp/test_out > $R/99_overall/output/logs/test_last.tsv 2>&1; echo "exit $?"; tail -1 $R/99_overall/output/logs/test_last.tsv
