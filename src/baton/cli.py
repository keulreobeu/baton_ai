"""Manual/native host adapter. Structured output only; no model or shell spawning."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .contracts import HarnessError, encode
from .gateway import Gateway, MockProvider, Request
from .state import Store


# What happened and what to do next, for the person who reads the error of a `baton` command.
ERROR_HELP = {
    "skills_not_approved": "승인하지 않았거나 승인한 뒤 바뀐 스킬이 있어 AI를 시작하지 않았습니다. `where`의 스킬을 `baton skills`로 확인해 승인하거나 지운 뒤 다시 실행해 주세요. BATON을 업데이트한 뒤 `baton-flow`가 나오면 `baton skills update`를 실행해 주세요.",
    "skills_unreadable": "스킬 폴더를 읽을 수 없습니다. 읽지 못한 스킬은 승인하지 않은 것으로 봅니다. 폴더의 읽기 권한과 자기 자신을 가리키는 링크가 있는지 확인해 주세요.",
    "skills_record_unreadable": "스킬 승인 기록을 읽을 수 없습니다. BATON 홈 폴더의 skills 폴더에 읽고 쓸 수 있는지 확인해 주세요.",
    "skill_answer_needs_window": "승인은 사람이 직접 터미널 창에서 답해야 합니다. AI나 스크립트를 거치지 말고 터미널에서 실행해 주세요.",
    "setup_needs_window": "첫 설정은 사람이 직접 터미널 창에서 답해야 합니다. 터미널을 열어 `baton setup`을 실행해 주세요. 상태만 보려면 `baton setup --check`를 쓰세요.",
    "lounge_not_included": "이 배포본에는 라운지가 없습니다. 라운지는 화면을 고치는 중이라 BATON 저장소를 받아 `pip install -e`로 설치한 경우에만 쓸 수 있습니다. 나머지 명령은 `baton --help`에 있습니다.",
    "skill_path_required": "저장소에 스킬이 여러 개 있습니다. `where`에 나온 폴더 하나를 `--path`로 지정해 주세요.",
    "skill_changed_since_shown": "확인한 뒤 스킬의 내용이 바뀌었거나 파일이 없어져 승인하지 않았습니다. `baton skills`로 다시 확인해 주세요.",
    "skill_exceptions_required": "막은 항목을 모두 예외로 승인하지 않아 설치하지 않았습니다. 필요 없는 스킬이면 `baton skills discard`로 버려 주세요.",
    "skill_conflict": "같은 이름의 승인하지 않은 스킬이 이미 있어 덮어쓰지 않았습니다. 그 스킬을 먼저 확인해 지우거나 승인해 주세요.",
    "skill_fetch_failed": "스킬을 받지 못했습니다. 저장소 이름, 커밋, 네트워크를 확인해 주세요. 비공개 저장소는 직접 내려받아 `--folder`로 지정해 주세요.",
    "request_file_not_found": "요청 파일을 찾을 수 없습니다. 파일 경로와 이름을 확인한 뒤 다시 실행해 주세요.",
    "request_file_unreadable": "요청 파일을 읽을 수 없습니다. 폴더가 아닌 파일을 지정했는지, 읽기 권한이 있는지 확인해 주세요.",
    "invalid_json_file": "요청 파일의 내용이 올바른 JSON이 아닙니다. JSON 문법을 고치고 UTF-8로 저장한 뒤 다시 실행해 주세요.",
    "input_too_large": "요청 파일이 한도인 128,000바이트보다 큽니다. 내용을 줄이거나 여러 요청으로 나누어 주세요.",
    "context_outside_scope": "`context_files`에 적은 파일이 Task의 허용 경로 밖이거나 금지 경로 안에 있습니다. 그 파일을 목록에서 빼거나 `scope`를 고친 뒤 다시 등록해 주세요.",
    "context_too_large": "AI에게 줄 내용이 한도보다 큽니다. 파일 하나는 24,000바이트, 목표와 파일을 모두 합해 32,000바이트까지입니다. `context_files`를 줄이거나 작업을 나누어 다시 등록해 주세요.",
    "unknown_task": "그 이름의 Task가 없습니다. `baton tasks`로 등록된 이름을 확인해 주세요.",
    "task_id_conflict": "같은 이름의 Task가 다른 내용으로 이미 등록되어 있습니다. `baton status`로 기존 Task를 확인하고, 새 작업이라면 task_id를 바꾸어 다시 등록해 주세요.",
    "task_not_ready": "Task가 실행을 시작할 수 있는 상태가 아닙니다. `baton status`로 상태를 확인하고, 멈추었거나 실패한 Task라면 `baton resume`으로 다시 준비한 뒤 실행해 주세요.",
    "task_cannot_resume": "이미 끝났거나 검토 또는 승인을 기다리는 Task라서 다시 시작할 수 없습니다. `baton status`로 상태를 확인하고, 기다리는 Task라면 `baton inbox`에서 필요한 결정을 확인해 주세요.",
    "worker_busy": "다른 실행이 이 Task나 작업 폴더, 저장소를 사용하고 있어 지금은 진행할 수 없습니다. `baton status`로 상태를 확인하고 그 실행이 끝난 뒤 다시 시도하시되, 실행이 끊긴 것 같다면 Task를 실행한 방식(이 컴퓨터 또는 Orca)에 맞게 정리해 주세요.",
    "worker_still_alive": "작업을 맡은 프로세스가 아직 살아 있는 것으로 보여 정리할 수 없습니다. 그 프로세스가 끝난 것을 확인한 뒤 다시 시도해 주세요.",
    "recovery_confirmation_required": "이전 실행이 끝났다는 기록이 없어 확인이 필요합니다. 그 프로세스가 정말 끝났는지 확인한 뒤 `baton resume`에 `--recover-running`을 붙여 실행해 주세요.",
    "execution_budget_exhausted": "Task에 정해 둔 실행 횟수나 전체 시간을 다 썼습니다. `baton report`로 지금까지의 결과를 확인하고, 더 필요하면 작업을 나누거나 한도를 조정해 새 task_id로 `baton create`를 실행해 주세요.",
    "dependency_not_completed": "먼저 끝나야 하는 선행 Task가 아직 완료되지 않았습니다. `baton status`로 선행 Task를 확인해 완료한 뒤 다시 실행하시고, 선행 Task가 취소되었다면 의존 관계를 고쳐 새 Task로 등록해 주세요.",
    "dependency_not_merged": "선행 Task의 변경이 이 Task가 사용할 코드에 아직 없습니다. 선행 Task의 브랜치를 이 Task의 작업 폴더(아직 없으면 현재 저장소)에 Git으로 병합한 뒤 다시 실행해 주세요.",
    "validation_not_ready": "지금은 이 Task를 검증할 수 있는 상태가 아닙니다. 먼저 `baton status`로 상태를 확인하고, 아직 완료되거나 취소되지 않은 Task라면 작성을 마친 뒤 `baton validate`를 실행해 주세요.",
    "approval_requires_validated_result": "지금은 이 Task를 승인할 수 있는 상태가 아닙니다. 먼저 `baton status`로 상태를 확인하고, 아직 완료되거나 취소되지 않은 Task라면 작성과 검증을 통과한 뒤 승인해 주세요.",
    "related_tests_required": "승인에 필요한 관련 테스트를 통과한 기록이 없습니다. `baton validate`에 `--stage checkpoint`를 붙여 실행하고, 통과한 뒤 다시 승인해 주세요.",
    "review_requires_assurance": "`--review`는 검증 강도가 `standard`나 `strict`인 Task에만 쓸 수 있습니다. `baton status`로 `assurance`를 확인하고, 필요하면 `baton assurance`로 강도를 올린 뒤 다시 실행해 주세요.",
    "changes_since_validation": "검증한 뒤에 파일이나 Task의 상태가 바뀌어 그 검증 결과를 사용할 수 없습니다. `baton status`로 상태를 확인하고 바뀐 내용을 살펴본 뒤, 아직 완료되거나 취소되지 않은 Task라면 `baton validate`로 다시 검증해 주세요.",
    "git_settings_changed": "AI나 테스트가 도는 동안 이 저장소의 Git 설정이 바뀌어 더 진행하지 않습니다. `baton git-settings`로 바뀐 항목을 보고, 직접 바꾼 것이 아니면 되돌려 주세요. 되돌리면 다시 진행됩니다. 직접 바꾼 것이면 `baton git-settings --accept`로 알려 주세요.",
    "checks_confinement_unavailable": "테스트가 작업 폴더 밖에 쓰지 못하게 막을 수 없어 실행하지 않았습니다. 최신 Codex와 Windows 11이 필요합니다. Codex를 업데이트한 뒤 다시 시도해 주세요. 프로젝트의 `.codex/config.toml`에 `TEMP`나 `TMP`를 정해 두었다면 그 줄을 빼 주세요. 이 프로젝트에서 제한 없이 테스트하려면 직접 `baton write-limit --set off`를 실행해 주세요.",
    "checks_write_limit_changed": "AI가 일하는 동안 테스트의 쓰기 제한이 꺼져서 다시 켜고 멈췄습니다. 직접 끈 것이면 실행 중인 작업이 없을 때 `baton write-limit --set off`를 다시 실행해 주세요. 직접 끄지 않았다면 AI가 한 일이니 변경을 살펴보신 뒤 `baton validate`로 다시 검증해 주세요.",
    "group_not_for_baton": "BATON 자체 저장소에서는 묶음을 쓸 수 없습니다. 작업을 하나씩 등록해 주세요.",
    "group_branch_exists": "이 묶음이 쓸 브랜치(`codex/group-이름`)가 이미 있습니다. 필요 없는 브랜치인지 확인해 직접 지우거나, 다른 이름의 묶음으로 다시 등록해 주세요.",
    "model_notes_invalid": "모델 조사 카드의 형식이 맞지 않습니다. `where`에 나온 곳을 고치고 다시 실행해 주세요.",
    "model_notes_sensitive": "모델 조사 카드에 비밀값이나 개인 정보로 보이는 글이 있습니다. `where`에 나온 곳에서 빼 주세요.",
    "model_notes_repeated": "같은 모델과 역할의 카드가 두 장 있습니다. 한 장으로 합쳐 주세요.",
    "model_notes_too_large": "모델 조사 카드가 너무 많거나 큽니다. 오래된 카드를 지우고 다시 실행해 주세요.",
    "model_notes_draft_missing": "모델 조사 초안이 없습니다. `--draft`로 초안 파일을 알려 주세요.",
    "model_notes_draft_changed": "확인한 뒤 초안이 바뀌었습니다. `baton routing notes`로 다시 확인해 주세요.",
    "model_notes_draft_has_ratings": "초안에는 사용자 평가를 넣을 수 없습니다. 평가는 `baton routing rate`로 남겨 주세요.",
    "model_notes_rating_model": "`--model`은 \"공급자 모델ID 사고수준\"으로 적어 주세요. 예: \"claude claude-opus-5-6 high\".",
    "plan_field_not_allowed": "작업 목록에는 이름, 목표, 완료 기준, 역할, 허용 경로, 의존 관계, 자료 파일, 검사만 적을 수 있습니다. `where`에 나온 항목을 빼고 다시 실행해 주세요.",
    "plan_paths_overlap": "허용 경로가 겹치는 두 작업은 한쪽이 다른 쪽을 기다려야 합니다. `where`의 두 작업 중 하나에 `depends_on`을 적거나 경로를 나누어 주세요.",
    "plan_criterion_without_task": "묶음의 완료 기준 가운데 맡은 작업이 없는 것이 있습니다. `where`의 기준을 작업의 `acceptance_criteria`에 글자 그대로 적어 주세요.",
    "group_task_approved_with_group": "묶음에 속한 작업은 하나씩 승인하지 않습니다. 모두 모인 뒤 `baton inbox`에서 묶음을 한 번 승인해 주세요.",
    "group_task_collected": "이 작업의 변경은 이미 묶음 브랜치에 모였습니다. 되돌리려면 `baton inbox`에서 묶음 전체에 답해 주세요.",
    "research_busy": "이 프로젝트에서 다른 조사가 이미 돌고 있습니다. 끝난 뒤 다시 실행해 주세요. 도는 조사가 없는데도 계속 나오면 `.local_runtime/research/weekly/running` 파일을 지워 주세요.",
    "research_nothing_waiting": "답을 기다리는 질문이 없습니다. `baton research ask`로 질문을 먼저 받아 주세요.",
    "research_questions_changed": "`--round`에 적은 질문 묶음이 지금 기다리는 것과 다릅니다. `baton research show`로 지금 질문을 확인해 주세요.",
    "research_already_searched": "이 묶음에서는 다른 질문의 웹 조사가 이미 끝났고 이 프로젝트와 맞춰 보는 일만 남았습니다. 같은 질문으로 `go`를 다시 실행하거나, `skip`으로 닫은 뒤 질문을 새로 받아 주세요.",
    "research_question_invalid": "질문이 없거나 300자보다 깁니다. `baton research show`에 나온 번호를 적거나 질문을 줄여 주세요.",
    "research_question_private": "질문에 밖으로 나가면 안 되는 말이 있어 검색하지 않았습니다. `where`에서 secret은 비밀값, secret_or_person은 연락처나 비밀값, project_name은 프로젝트나 사람의 이름, file_path는 파일 경로입니다. `--text`로 바꿔 적어 주세요.",
    "research_ai_disabled": "이 프로젝트의 설정에서 Claude를 꺼 두어 조사하지 않았습니다.",
    "research_ai_billing_blocked": "구독이 아니라 돈이 드는 경로로 Claude를 부를 수 있는 설정이 있어 시작하지 않았습니다. API 키와 기본 주소 설정을 빼고 다시 실행해 주세요.",
    "research_ai_auth_not_confirmed": "Claude Code의 구독 로그인을 확인하지 못해 시작하지 않았습니다. 터미널에서 `claude`를 열어 로그인해 주세요.",
    "research_ai_cli_not_found": "Claude Code를 찾지 못했습니다. 설치한 뒤 다시 실행해 주세요.",
    "research_ai_cli_controls_unsupported": "설치된 Claude Code에는 웹과 파일을 나눠 막는 기능이 없습니다. `claude update`로 올린 뒤 다시 실행해 주세요.",
    "state_directory_must_be_local_runtime": "상태 폴더는 작업 폴더의 `.local_runtime` 안에 있어야 합니다. `--state-dir`을 그 안의 경로로 바꾸거나 빼고 다시 실행해 주세요.",
    "invalid_input_or_storage": "입력 값이 올바르지 않거나 파일 또는 저장소를 읽고 쓰지 못했습니다. 요청 내용과 폴더 권한, 디스크 공간을 확인한 뒤 다시 실행해 주세요.",
}


def error_help(code):
    """The Korean explanation of an error code, or None."""
    return ERROR_HELP.get(code)


def read_json(path):
    try:
        target = Path(path)
        size = target.stat().st_size
        if target.is_dir():
            raise HarnessError("request_file_unreadable")
        if size > 128_000:
            raise HarnessError("input_too_large")
        return json.loads(target.read_text(encoding="utf-8-sig"))
    except HarnessError:  # a ValueError too, so keep its code from the last clause
        raise
    except (FileNotFoundError, NotADirectoryError):
        raise HarnessError("request_file_not_found") from None
    except OSError:
        raise HarnessError("request_file_unreadable") from None
    except ValueError:  # includes UnicodeError and JSONDecodeError
        raise HarnessError("invalid_json_file") from None


def main(argv=None, *, workspace=None):
    workspace = Path(workspace or Path.cwd()).resolve()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state-dir", default=".local_runtime/harness")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    s = sub.add_parser("status"); s.add_argument("--task")
    s = sub.add_parser("new-task"); s.add_argument("--request", required=True)
    s = sub.add_parser("run"); s.add_argument("--task", required=True); s.add_argument("--host", default="codex")
    s = sub.add_parser("submit"); s.add_argument("--job", required=True); s.add_argument("--result", required=True)
    for name in ("checkpoint", "context", "resume", "stop"):
        s = sub.add_parser(name); s.add_argument("--task", required=True)
        if name == "resume":
            s.add_argument("--recover-running", action="store_true", help="Operator confirms old worker is dead; invalidate old lease")
    s = sub.add_parser("events"); s.add_argument("--after", type=int, default=0)
    s = sub.add_parser("budget"); s.add_argument("--provider", choices=("mock",), default="mock")
    s = sub.add_parser("mock-call"); s.add_argument("--request", required=True)
    args = p.parse_args(argv)
    try:
        directory = (workspace / args.state_dir).resolve()
        if not directory.is_relative_to(workspace / ".local_runtime"):
            raise HarnessError("state_directory_must_be_local_runtime")
        store = Store(directory / "runs.db", workspace)
        if args.command == "doctor":
            result = {"schema_version": 1, "state_db": str(store.path), "provider": "mock_only",
                      "native_agent_execution": "host_owned",
                      "hosts": {"codex": "manual_or_native_handoff", "cli": "manual_handoff",
                                "claude": "manual_handoff_native_not_run", "antigravity": "manual_handoff_native_not_run"}}
        elif args.command == "new-task":
            result = store.new_task(read_json(args.request))
        elif args.command == "run":
            result = store.claim(args.task, host=args.host)
        elif args.command == "submit":
            job = read_json(args.job)
            result = store.complete(job["run_id"], job["lease"], read_json(args.result))
        elif args.command == "status":
            result = store.status(args.task)
        elif args.command == "events":
            result = store.events(after=args.after)
        elif args.command == "resume":
            result = store.resume(args.task, recover_running=args.recover_running)
        elif args.command == "budget":
            result = Gateway(store, MockProvider()).budget()
        elif args.command == "mock-call":
            result = Gateway(store, MockProvider()).complete(Request(**read_json(args.request)))
        else:
            result = getattr(store, args.command)(args.task)
        print(encode(result))
        return 0
    except HarnessError as exc:
        print(encode({"status": "error", "error": str(exc)}))
        return 2
    except (OSError, ValueError, TypeError, KeyError):
        print(encode({"status": "error", "error": "invalid_input_or_storage"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
