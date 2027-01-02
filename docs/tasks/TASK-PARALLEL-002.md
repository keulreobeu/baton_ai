# TASK-PARALLEL-002 — 목표 하나를 여러 Task로 나눠 함께 실행하고 한 번에 승인 (P2~P5)

```toml
kind = "task"
id = "TASK-PARALLEL-002"
status = "verified"
owner = "Claude Code"
level = 3
specs = ["docs/specs/PARALLEL-001.md"]
plan = "docs/plans/parallel-group.md"
adr = "docs/adr/ADR-PARALLEL-001.md"
scope = ["README.md", "docs/plans/parallel-group.md", "docs/sdd/traceability.json", "docs/tasks/TASK-PARALLEL-002.md", "docs/tasks/current.md", "docs/validation/parallel-group.md", "docs/validation/parallel-worker.md", "src/baton/auto_review.py", "src/baton/autocommit.py", "src/baton/cli.py", "src/baton/dashboard.py", "src/baton/group.py", "src/baton/group_run.py", "src/baton/group_split.py", "src/baton/inbox.py", "src/baton/isolation.py", "src/baton/managed.py", "src/baton/managed_cli.py", "src/baton/notify.py", "src/baton/orchestrator.py", "src/baton/parallel.py", "src/baton/quota_wait.py", "src/baton/static/dashboard.css", "src/baton/static/dashboard.html", "src/baton/static/dashboard.js", "tests/test_cli_help.py", "tests/test_error_help.py", "tests/test_group.py"]
acs = ["PARALLEL-001-AC-01", "PARALLEL-001-AC-02", "PARALLEL-001-AC-03", "PARALLEL-001-AC-04", "PARALLEL-001-AC-05", "PARALLEL-001-AC-06", "PARALLEL-001-AC-07", "PARALLEL-001-AC-08", "PARALLEL-001-AC-09", "PARALLEL-001-AC-10", "PARALLEL-001-AC-11", "PARALLEL-001-AC-12", "PARALLEL-001-AC-13"]

[[verification]]
command = "GitHub Actions verify.yml run 52817134275 (pull_request, headSha b662a71): plan, offline windows-latest 3.11/3.12, gate"
result = "passed"
tests_run = 1262
failures = 0
errors = 0
skipped = 0
expected_failures = 0
evidence = "docs/validation/parallel-group.md"
acs = ["PARALLEL-001-AC-01", "PARALLEL-001-AC-02", "PARALLEL-001-AC-03", "PARALLEL-001-AC-04", "PARALLEL-001-AC-05", "PARALLEL-001-AC-06", "PARALLEL-001-AC-07", "PARALLEL-001-AC-08", "PARALLEL-001-AC-09", "PARALLEL-001-AC-10", "PARALLEL-001-AC-11", "PARALLEL-001-AC-12", "PARALLEL-001-AC-13"]

[independent_review]
result = "passed"
evidence = "docs/validation/parallel-group.md"
```

2026-12-31 (KST) 사용자가 "밤동안 작업 돌려둘껀데", "내일 아침 10시까지 진행할 수 있는거 전부 진행해서 보고하도록 해 / 어지간한건 스스로 판단해서 넘어가고"라고 했다. 승인된 PARALLEL-001의 P2부터 P5까지를 한 브랜치에 쌓아 구현하라는 뜻으로 읽었다. main 병합과 실제 AI 실행은 포함하지 않는다.
이 단계에서 PARALLEL-001의 기준 13개를 추적표에 모두 등록했다. AC-04와 AC-05는 [TASK-PARALLEL-001](TASK-PARALLEL-001.md)에서 구현했다.

| 기준 | 시험 (`tests/test_group.py`) |
|---|---|
| AC-01 | `test_the_lead_writes_a_list_and_nothing_else`, `test_a_list_refused_twice_or_a_lead_that_writes_goes_to_a_person`, `test_a_lead_at_its_limit_hands_over_to_the_next_ai` |
| AC-02 | `test_a_list_is_checked_before_anyone_sees_it`, `test_only_a_group_can_put_a_task_into_a_group`, `test_the_lead_writes_a_list_and_nothing_else` |
| AC-03 | `test_the_shown_plan_is_registered_whole_or_not_at_all`, `test_an_approved_plan_starts_from_the_present_commit`, `test_a_branch_of_that_name_is_left_alone`, `test_the_page_shows_a_group_and_takes_its_answer` |
| AC-06 | `test_only_a_person_raises_the_number_of_runs`, `test_a_task_waits_when_others_met_every_limit`, `test_a_reset_too_far_away_is_a_persons_matter`, `test_a_raised_limit_goes_on_where_the_limit_came`, `test_a_run_refused_by_the_limit_is_no_try` |
| AC-07 | `test_finished_tasks_come_together_and_one_answer_completes_them`, `test_standard_asks_about_findings_and_reviews_the_whole`, `test_unclear_checks_changed_files_and_secrets_stop_one_task`, `test_edits_after_the_checks_are_not_taken`, `test_a_task_raised_to_strict_is_not_taken_on_its_old_evidence` |
| AC-08 | `test_a_change_that_breaks_the_others_goes_back_once`, `test_a_second_break_goes_to_a_person_who_can_start_the_task_over`, `test_a_crash_around_the_move_is_finished_or_undone`, `test_an_open_or_moved_branch_waits_for_a_person`, `test_a_pause_or_cancel_during_the_checks_moves_nothing`, `test_a_combined_tree_keeps_deletions_and_refuses_two_changes_of_one_file`, `test_a_parallel_worker_finishes_a_group_by_itself`, `test_the_folder_of_a_fix_belongs_to_no_other_task`, `test_an_unexpected_error_stops_one_step_and_not_the_worker`, `test_a_folder_deleted_by_hand_does_not_block_a_restart` |
| AC-09 | `test_finished_tasks_come_together_and_one_answer_completes_them` |
| AC-10 | `test_one_stopped_task_stops_only_what_waits_for_it`, `test_a_pause_keeps_what_is_finished_and_a_cancel_ends_the_rest`, `test_a_question_during_a_pause_is_still_asked`, `test_a_dead_run_is_settled_by_the_worker_or_a_resume` |
| AC-11 | `test_strict_needs_an_ai_that_writes_nothing_and_its_pass`, `test_a_whole_that_cannot_be_reviewed`, `test_standard_asks_about_findings_and_reviews_the_whole`, `test_standard_without_another_ai_says_that_nobody_reviewed_the_whole` |
| AC-12 | `test_finished_tasks_come_together_and_one_answer_completes_them`, `test_approval_is_for_everything_or_nothing`, `test_an_open_or_moved_branch_waits_for_a_person`, `test_a_branch_changed_after_the_checks_is_not_offered_for_approval`, `test_one_stopped_task_stops_only_what_waits_for_it` |
| AC-13 | `test_a_failed_whole_is_planned_again_around_what_is_done`, `test_a_new_plan_waits_until_the_old_tasks_have_stopped`, `test_a_move_that_nobody_noted_comes_before_a_new_plan_or_a_cancel`, `test_a_dead_run_is_settled_by_the_worker_or_a_resume` |

## Route

Route A. 승인된 계약, 계획, ADR이 설계를 덮는다.

## 구조

- `group.py`: 묶음 기록, 계획 검사, 시작 조건, 사람의 답. AI를 부르지 않는다.
- `group_run.py`: 통과한 Task를 묶음 브랜치에 모으고 전체를 검사한다. worker가 한 번에 한 단계씩 한다.
- `group_split.py`: 총괄 AI에게 작업 목록만 받는다.

## 계약에 없어 정한 것

- 구성 Task의 이름은 `<묶음>-<이름>`이다. 계획의 역할은 배정표의 작성, 설계, 조사 역할만 받는다.
- 완료 기준은 묶음의 문장을 그대로 옮겨 적어야 맡은 것으로 본다. Task만의 기준을 더 적을 수 있다.
- 합칠 때 `git merge-tree` 대신 바뀐 경로만 묶음 브랜치의 최신 상태에 얹는다. 폴더 이름 변경을 Git이 짐작해 파일을 옮기는 일을 막는다. 같은 파일을 둘이 바꿨으면 멈춘다.
- 다시 나누기를 고르면 새 계획을 정할 때까지 새 시작과 합치기를 멈춘다. 총괄 AI가 본 상태가 바뀌지 않게 하기 위해서다. 새 계획이 싫으면 `discard`로 버리고 지금 Task로 계속한다. 쓴 횟수는 되돌리지 않는다.
- 결과를 끝까지 내지 못한 검사(시간 초과, 건너뛴 테스트, 한도에 걸린 전체 검토)는 `retry`로 다시 한다. 확인된 실패에는 이 답이 없다.
- `raise_limit`은 끝나지 않은 Task 수의 5배만큼 올린다. 계획이 없는 동안의 상한은 10회다.
- 총괄 AI와 전체 검토는 worker 안에서 돌고 `--parallel`의 자리를 쓰지 않는다. 한 번에 하나만 돈다.
- 한도 미룸은 worker가 시작할 때만 본다. `baton run`을 직접 치면 미루지 않는다.
- `--once`는 Task마다 한 번만 시작한다. 합친 뒤 실패해 돌아온 Task는 다음 worker가 고친다.

- `raise_limit` 뒤에는 상한 때문에 검토만 못 한 Task의 검사와 검토를 worker가 다시 한다. 상한에 막혀 AI를 부르지 못한 시도는 돌려준다.
- 예상하지 못한 오류는 그 Task나 묶음 하나만 `group_step_failed`로 멈추고 worker는 계속한다.
- 계획과 요청의 검사에는 `argv`와 `acs`만 적을 수 있다. 승인하는 사람이 보지 못하는 필드를 두지 않기 위해서다. 묶음 밖의 Task에는 이 제한이 없다.

## 남은 일

- 첫 실제 묶음(2027-01-02)은 끝까지 통과했다. 그때 나온 불편과 아직 확인하지 못한 것은 검증 기록에 있다.
- 총괄 AI와 전체 검토의 토큰 수는 관제 화면의 합계에 아직 들어가지 않는다. 실행 횟수에는 들어간다.

## 검증

[검증 기록](../validation/parallel-group.md)
