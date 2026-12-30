set -e
git worktree add -q --detach ../before e4c5059
python -c "import os;print('cpu',os.cpu_count())"; git config --show-origin core.autocrlf || true
python -X utf8 measure/drive.py ../before before
