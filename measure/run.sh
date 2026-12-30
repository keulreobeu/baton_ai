set -e
export TMP="$1" TEMP="$1"; mkdir -p "$1"
git worktree add -q --detach ../before e4c5059
git worktree add -q --detach ../after HEAD
wall() { (cd ../$1; echo "V1 $1 $2 $(PYTHONPATH=src python -X utf8 "$GITHUB_WORKSPACE/measure/v1time2.py" run "$(git rev-parse dc66793)" "$GITHUB_WORKSPACE/measure/ids.json" split)") | cut -c1-1500 | tee -a "$GITHUB_STEP_SUMMARY"; }
wall after; M_JOURNAL=0 wall after journal-file; wall after; M_JOURNAL=0 wall after journal-file
M_QUICK=0 wall after real-git
BATON_V1_QUICK_GIT=1 python -X utf8 measure/drive.py ../after quick
