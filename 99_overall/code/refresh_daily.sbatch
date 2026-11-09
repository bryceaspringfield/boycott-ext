#!/bin/bash
#SBATCH -J boycott_daily
#SBATCH -c 1
#SBATCH --mem=2G
#SBATCH -t 30
#SBATCH -o /home/baspring/projects/independent/boycott_ext/99_overall/output/logs/daily_%j.out
# The daily list refresh: fetches the three source lists, rebuilds the four extension packages, tests them, and commits and
# pushes when a list changed; re-arms itself for 06:00 ET the next day first. Writes one status line to 99_overall/output/logs/status.txt.
#   bash ~/.claude/skills/efficiency/autosub.sh 99_overall/code/refresh_daily.sbatch      (once; each run submits the next)
R=/home/baspring/projects/independent/boycott_ext
PY=/home/baspring/.conda/envs/browser/bin/python3
cd $R || exit 1
bash /home/baspring/.claude/skills/efficiency/autosub.sh --begin=tomorrow-06:00 $R/99_overall/code/refresh_daily.sbatch > /dev/null
stamp() { echo "$(date '+%F %H:%M ET') job $SLURM_JOB_ID: $*" > $R/99_overall/output/logs/status.txt; }
$PY -I 10_lists/code/refresh.py; rc=$?
$PY -I 10_lists/code/enrich_domains.py || echo "domain lookup failed; cached domains kept"
[ $rc -eq 0 ] || stamp "refresh exit $rc (a source failed or shrank by half; previous list kept)"
$PY -I 20_extension/code/build.py > /dev/null || { stamp "build failed"; exit 1; }
if [ -z "$(git status --porcelain -- 10_lists/output 00_common/input)" ]; then  # untracked files count as changes
  [ $rc -eq 0 ] && stamp "no list changed"
  find $R/99_overall/output/logs -name 'daily_*.out' -mtime +14 -delete
  exit 0
fi
$PY -I 20_extension/code/test_ext.py $R/20_extension/.temp/test_out > $R/99_overall/output/logs/test_last.tsv 2>&1 || { stamp "lists changed; extension test failed (99_overall/output/logs/test_last.tsv); not committed"; exit 1; }
git add 10_lists/output 00_common/input && git commit -q -m "Lists refreshed $(date +%F): $(git diff --cached --stat -- 10_lists/output 00_common/input | tail -1)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01HeJ1UApbc7WTeGR9CRt13Q" && git push -q origin main
[ $rc -eq 0 ] && stamp "lists changed; tests passed; committed $(git rev-parse --short HEAD)"
find $R/99_overall/output/logs -name 'daily_*.out' -mtime +14 -delete
