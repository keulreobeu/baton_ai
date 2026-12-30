set -e
git worktree add -q --detach ../before e4c5059
git worktree add -q --detach ../after HEAD
wall() { (cd ../$1; echo "V1 $1 $(PYTHONPATH=src python -X utf8 "$GITHUB_WORKSPACE/measure/v1time2.py" run "$(git rev-parse dc66793)" "$GITHUB_WORKSPACE/measure/ids.json" split)") | cut -c1-900 | tee -a "$GITHUB_STEP_SUMMARY"; }
wall before; wall after; wall after
python -X utf8 measure/drive.py ../after after
BATON_V1_QUICK_GIT=1 python -X utf8 measure/drive.py ../after quick
(cd ../after; PYTHONPATH=src python -X utf8 -m unittest tests.test_quick_git) || true
