set -e
if [ "$1" = check ]; then PYTHONPATH=src python -X utf8 -m unittest tests.test_quick_git tests.test_sdd tests.test_managed_harness tests.test_parallel tests.test_scope_path tests.test_verify_environment tests.test_sdd; exit; fi
if [ "$1" = full ]; then PYTHONPATH=src python -X utf8 scripts/verify_environment.py --base e4c5059 2>&1 | tail -60; exit 0; fi
export TMP="$1" TEMP="$1"; mkdir -p "$1"
git worktree add -q --detach ../before e4c5059
git worktree add -q --detach ../after HEAD
wall() { (cd ../$1; echo "V1 $1 $2 $(PYTHONPATH=src python -X utf8 "$GITHUB_WORKSPACE/measure/v1time2.py" run "$(git rev-parse dc66793)" "$GITHUB_WORKSPACE/measure/ids.json" ${3:-split})") | cut -c1-1500 | tee -a "$GITHUB_STEP_SUMMARY"; }
wall before; wall after; wall after; wall after; M_QUICK=0 wall after real-git
BATON_V1_QUICK_GIT=1 python -X utf8 measure/drive.py ../after v1-profile || true
