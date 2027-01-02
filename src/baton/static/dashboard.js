"use strict";

(() => {
  const { request, showMessage } = window.baton;
  const place = (id) => document.getElementById(id);
  const words = {
    state: { CREATED: "등록됨", READY: "실행 대기", PLANNING: "준비 중", RUNNING: "실행 중", VALIDATING: "테스트·검토 중",
      REVIEW_REQUIRED: "승인 필요", WAITING_FOR_APPROVAL: "초안 확인 필요", WAITING_FOR_PROVIDER: "공급자 대기", RETRYING: "재시도 중",
      QUOTA_EXHAUSTED: "한도 소진", PAUSED: "일시 정지", FAILED: "실패", BLOCKED: "막힘", INTERRUPTED: "중단됨", COMPLETED: "완료", CANCELLED: "취소됨",
      ready: "실행 대기", running: "실행 중", paused: "멈춤", waiting: "한도 대기", closed: "종료",
      splitting: "작업을 나누는 중", planned: "계획 승인 필요", stopped: "나누지 못함", completed: "완료", cancelled: "취소됨", COLLECTED: "묶음에 모음" },
    level: { fast: "빠름", standard: "표준", strict: "엄격" },
    check: { passed: "통과", failed: "실패", stopped: "끝내지 못함", stale: "변경 뒤 다시 필요", changes_requested: "수정 필요", unresolved: "지적이 남음", not_reviewed: "검토하지 못함" },
    area: { many_files: "파일 3개 이상", many_lines: "80줄 이상", tests: "테스트", auth: "인증", database: "DB", ci: "CI 설정" },
    cause: { hypothesis: "가설", implementation: "구현", resources: "자원 부족", measurement: "측정", none: "이상 없음" },
    answer: { approve: "승인", retry: "다시 실행", recover: "정리 후 다시 실행", answer: "답하기", cancel: "Task 취소", continue: "이어서 실행", discard: "버리고 이어서",
      promote: "Task 초안으로 저장", stop: "실험 마침", accept_plan: "계획 승인", replan: "남은 일 다시 나누기", restart: "처음부터 다시 작성",
      collect: "지적이 남은 채로 모으기", review: "검토만 다시", raise_limit: "실행 횟수 늘리기" },
    reason: { review_required: "테스트를 통과해 승인을 기다립니다", worker_stopped: "실행하던 프로세스가 사라졌습니다", quota_wait_expired: "한도 대기 시간이 끝났습니다",
      skills_not_approved: "승인하지 않았거나 바뀐 스킬이 있어 AI를 시작하지 않았습니다. 라운지의 스킬이나 baton skills에서 확인해 주세요",
      validation_failed: "테스트가 실패했습니다", clean_check_failed: "새 폴더에서 테스트가 실패했습니다", auto_review_missing: "현재 변경에 대한 교차 검토가 없습니다", auto_review_not_passed: "교차 검토를 통과해야 합니다",
      clean_check_not_passed: "새 폴더 확인을 통과해야 합니다", independent_review_required: "독립 검토 증거가 필요합니다", validation_required: "테스트 통과가 필요합니다", related_tests_required: "관련 테스트와 문서 검사를 통과해야 합니다",
      integration_evidence_required: "통합 증거가 필요합니다", official_v3_unresolved: "실패한 전체 검증이 남아 있습니다", execution_budget_exhausted: "실행 횟수나 시간을 다 썼습니다",
      provider_chain_exhausted: "쓸 수 있는 공급자가 없습니다", quota: "구독 한도에 걸렸습니다", auth: "로그인이 필요합니다", checkpoint: "중간 점검 지점입니다", experiment_limit: "실험 횟수를 다 썼습니다",
      time_limit: "시간 상한에 닿았습니다", same_failure_twice: "같은 실패가 두 번 이어졌습니다", cause_not_agreed: "두 공급자가 원인에 합의하지 못했습니다",
      measurement_suspected: "점수를 믿을 수 있는지 의심됩니다", nothing_kept: "남긴 변경이 없습니다", state_changed_since_shown: "화면을 연 뒤 상태가 바뀌었습니다. 다시 확인해 주세요",
      dependency_not_merged: "선행 Task의 변경이 아직 없습니다. 그 브랜치를 병합하세요. 고쳐서 반영했다면 git merge -s ours 브랜치 로 표시할 수 있습니다", dependency_cancelled: "선행 Task가 취소됐습니다", changes_since_validation: "테스트한 뒤 파일이 바뀌었습니다. 다시 검증해 주세요",
      sensitive_commit_path: "커밋할 수 없는 경로(data, logs, 키 등)가 들어 있습니다", secret_in_commit: "비밀값처럼 보이는 내용이 있어 커밋하지 않았습니다", commit_file_too_large: "5MB가 넘는 파일은 커밋하지 않습니다",
      user_index_not_empty: "작업 폴더에 직접 스테이징한 변경이 있습니다", ambiguous_file_name: "한 파일을 가리키는 이름이 둘입니다(링크이거나 대소문자만 다른 이름)", git_identity_missing: "Git 사용자 이름과 이메일을 먼저 설정해 주세요", autocommit_git_failed: "Git이 커밋하지 못했습니다",
      worktree_head_changed: "작업 폴더에 다른 커밋이 생겼습니다", autocommit_requires_codex_branch: "작업 폴더가 다른 브랜치로 바뀌었습니다", commit_too_many_files: "파일이 200개를 넘어 커밋하지 않습니다",
      unsafe_commit_path: "작업 폴더 밖을 가리키는 파일이 있습니다", autocommit_manifest_mismatch: "커밋할 파일이 테스트한 파일과 다릅니다", autocommit_index_recovery_required: "작업 폴더의 스테이징 상태를 먼저 정리해야 합니다",
      author_question: "작성 AI가 질문했습니다", question_limit_reached: "질문 두 번에 이미 답했습니다. 취소하고 요구를 정리해 새 Task로 등록해 주세요", question_workspace_changed: "질문한 뒤 작업 폴더가 바뀌었습니다. 되돌린 뒤 답해 주세요",
      answer_text_required: "답을 적어 주세요", answer_too_long: "답은 2,000자까지 쓸 수 있습니다", answer_looks_sensitive: "비밀값이나 개인정보로 보이는 내용이 있어 저장하지 않았습니다", answer_not_text: "저장할 수 없는 글자가 있습니다",
      ladder_exhausted: "올릴 단계가 없는데 같은 테스트가 또 실패했습니다", validation_state_changed: "테스트하는 동안 파일이 바뀌었습니다", changes_hidden_from_git: "Git에 보이지 않게 바뀐 파일이 있습니다", git_settings_changed: "작업하는 동안 Git 설정이 바뀌었습니다. baton git-settings로 확인해 주세요", checks_confinement_unavailable: "테스트가 폴더 밖에 쓰지 못하게 막을 수 없어 멈췄습니다. Codex를 업데이트하거나 baton write-limit을 확인해 주세요", checks_write_limit_changed: "AI가 일하는 동안 테스트의 쓰기 제한이 꺼져 다시 켜고 멈췄습니다", commit_content_differs: "Git이 테스트한 것과 다른 내용을 커밋하려 해 멈췄습니다", starting_files_changed: "시작할 때의 파일을 다시 만들 수 없습니다", file_record_changed: "시작할 때 적어 둔 파일 기록이 바뀌었습니다", validation_record_unreadable: "테스트 기록을 읽을 수 없습니다", validation_tests_skipped: "건너뛴 테스트가 있습니다",
      required_tests_not_executed: "꼭 필요한 테스트가 실행되지 않았습니다", validation_tests_not_run: "실행된 테스트가 없습니다", validation_failure_unclear: "검사가 실패했지만 원인을 알 수 없습니다",
      group_plan_ready: "나눈 계획을 확인하고 승인해 주세요", group_review_required: "모두 모았고 마지막 검사를 통과했습니다. 전체를 승인할 수 있습니다", group_review_findings: "테스트는 통과했지만 전체 검토에 지적이 남았습니다. 지적을 확인한 뒤 결정해 주세요", group_review_missing: "테스트는 통과했지만 전체 검토를 하지 못했습니다. 확인한 뒤 결정해 주세요", group_review_not_passed: "전체 검토를 통과하지 못해 승인할 수 없습니다",
      group_checks_failed: "함께 모은 상태에서 테스트가 실패했습니다", group_checks_stopped: "모은 상태의 검사를 끝내지 못했습니다", group_run_limit: "AI 실행 횟수의 상한에 닿았습니다", group_task_stopped: "멈춘 Task가 있습니다. 그 Task에 답하거나 남은 일을 다시 나눌 수 있습니다",
      group_review_too_large: "전체 변경이 너무 커서 엄격 강도의 검토를 할 수 없습니다", group_branch_checked_out: "묶음 브랜치가 다른 작업 폴더에 열려 있습니다. 닫으면 이어서 모읍니다", group_branch_moved: "묶음 브랜치에 BATON이 만들지 않은 변화가 있습니다",
      group_step_failed: "이 단계에서 예상하지 못한 오류가 났습니다", group_branch_missing: "묶음 브랜치가 없습니다", group_branch_exists: "같은 이름의 브랜치가 이미 있습니다", group_has_no_tasks: "남은 Task가 없습니다", group_merge_conflict: "두 Task가 같은 파일을 바꿔 모을 수 없습니다", checks_changed_files: "검사가 파일을 바꿨습니다",
      group_task_approved_with_group: "완료 승인은 묶음에서 한 번에 합니다", replan_limit_reached: "다시 나누기 두 번을 이미 썼습니다", group_is_full: "Task가 이미 8개라 더 나눌 수 없습니다", quota_reset_after_limit: "한도가 24시간 안에 풀리지 않습니다", lead_changed_files: "나누기만 해야 할 AI가 파일을 바꿔 결과를 버렸습니다",
      plan_not_a_list: "총괄 AI의 답을 계획으로 읽을 수 없습니다", plan_paths_overlap: "서로 기다리지 않는 Task의 경로가 겹칩니다", plan_task_count: "Task는 2개에서 8개여야 합니다", plan_criterion_without_task: "맡은 Task가 없는 완료 기준이 있습니다", plan_path_outside_group: "묶음 밖의 경로가 있습니다", task_id_conflict: "같은 이름의 Task가 이미 있습니다",
      no_decision_required: "이미 처리된 일입니다" },
  };
  const say = (kind, value) => (value === null || value === undefined ? "" : words[kind][value] || String(value));
  let armed = null;
  let busy = false;

  function make(tag, text, kind) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    if (kind) node.className = kind;
    return node;
  }
  const number = (value) => (typeof value === "number" ? value.toLocaleString("ko-KR", { maximumFractionDigits: 6 }) : "없음");

  function tokens(usage) {
    if (usage === null) return "모름";
    const parts = Object.entries(usage).map(([name, row]) => {
      const missing = row.unclear ? `, ${row.unclear}회는 모름` : "";
      if (row.unclear === row.calls && row.input + row.output === 0) return `${name}: ${row.calls}회 실행, 토큰 모름`;
      return `${name}: ${row.calls}회 실행, 입력 ${number(row.input)}, 출력 ${number(row.output)}${missing}`;
    });
    return parts.join(" / ") || "기록 없음";
  }

  function list(values) {
    const node = make("ul");
    values.forEach((value) => node.append(make("li", value)));
    return node;
  }

  function table(names, rows) {
    const node = make("table");
    const head = make("tr");
    names.forEach((name) => { const cell = make("th", name); cell.scope = "col"; head.append(cell); });
    const top = make("thead"); top.append(head);
    const body = make("tbody");
    rows.forEach((cells) => {
      const line = make("tr");
      cells.forEach((cell) => { const box = make("td"); box.append(cell instanceof Node ? cell : document.createTextNode(cell)); line.append(box); });
      body.append(line);
    });
    node.append(top, body);
    return node;
  }

  function answers(item, target) {
    const word = (name) => target.group && name === "cancel" ? "묶음 취소" : say("answer", name);
    const box = make("div", null, "answers");
    const show = () => {
      box.replaceChildren();
      Object.entries(item.answers).forEach(([name, meaning]) => {
        const button = make("button", word(name), `button ${name === "approve" || name === "accept_plan" || name === "continue" || name === "answer" ? "button-primary" : "button-secondary"}`);
        button.type = "button"; button.title = meaning;
        button.addEventListener("click", () => confirm(name, meaning));
        box.append(button);
      });
      Object.values(item.unavailable).forEach((reason) => box.append(make("p", say("reason", reason), "muted")));
    };
    const confirm = (name, meaning) => {
      if (armed) armed();
      armed = () => { armed = null; show(); };
      const yes = make("button", `${word(name)} 확정`, "button button-primary"); yes.type = "button";
      const field = name === "answer" ? make("textarea") : null;
      if (field) { field.maxLength = 2000; field.rows = 4; field.setAttribute("aria-label", "질문에 대한 답"); }
      const no = make("button", "그만두기", "button button-secondary"); no.type = "button";
      no.addEventListener("click", () => armed && armed());
      yes.addEventListener("click", async () => {
        if (field && !field.value.trim()) { showMessage(say("reason", "answer_text_required"), "error-text"); field.focus(); return; }
        yes.disabled = no.disabled = true; busy = true;
        try {
          const done = await request("api/answer", { method: "POST", body: JSON.stringify({ ...target, answer: name, token: item.token, ...(field ? { text: field.value } : {}) }) });
          showMessage(done.commit ? `${done.task}: 승인했습니다. ${committed(done.commit)}` : done.draft ? `저장했습니다: ${done.draft.task}` : `${done.task || done.experiment || done.group}: ${word(name)} 처리했습니다.`, done.commit && done.commit.error ? "error-text" : "success-text");
        } catch (error) { showMessage(say("reason", error.message), "error-text"); }
        armed = null; busy = false; await load(true);
      });
      box.replaceChildren(make("p", `${meaning}: 확정할까요?`, "confirm"), ...(field ? [field] : []), yes, no); (field || yes).focus();
    };
    show();
    return box;
  }

  // LOST-TESTS-001: a warning only; the answers stay as they are.
  const lostTests = (item) => item.lost_tests ? [make("p", `주의: ${item.lost_tests.message}`, "error-text"), list(item.lost_tests.lines)] : [];

  function pendingTask(item) {
    const box = make("article", null, "item");
    box.append(make("h3", item.task), make("p", say("reason", item.reason)), make("p", item.objective));
    item.answered_questions.forEach((past) => box.append(make("p", `지난 질문: ${past.question} / 답: ${past.answer}`, "muted")));
    if (item.question) box.append(make("p", `질문: ${item.question}`, "advice"));
    const facts = [`상태: ${say("state", item.state)}, 시도 ${item.attempt}/${item.max_attempts}`, `테스트: ${item.validation_passed ? "통과" : "통과하지 않음"}`];
    if (item.write_limit_off) facts.push("쓰기 제한: 꺼진 채로 테스트함");
    if (item.left_to_ci) facts.push(`GitHub에서 돌릴 테스트 ${item.left_to_ci}개 (이 PC에서는 돌리지 않음)`);
    if (item.assurance) facts.push(`강도: ${say("level", item.assurance)}`);
    if (item.choice_reason) facts.push(`고른 이유: ${item.choice_reason}`);
    if (item.auto_review) facts.push(`교차 검토: ${say("check", item.auto_review.status)}${item.auto_review.reason ? ` (${item.auto_review.reason})` : ""}`);
    if (item.clean_check) facts.push(`새 폴더 확인: ${say("check", item.clean_check.status)}${item.clean_check.reason ? ` (${item.clean_check.reason})` : ""}`);
    if (item.reason === "skills_not_approved" && item.provider_check) facts.push(`승인이 필요한 스킬: ${item.provider_check}`);
    facts.push(item.changed_files === null ? "바뀐 파일: 확인할 수 없음" : `바뀐 파일 ${item.changed_file_count}개${item.changed_files.length ? `: ${item.changed_files.join(", ")}` : ""}`);
    box.append(list(facts), ...lostTests(item));
    if (item.auto_review && item.auto_review.findings && item.auto_review.findings.length) {
      box.append(make("p", "검토 지적"), list(item.auto_review.findings.map((f) => `${f.file}${f.line ? `:${f.line}` : ""} ${f.problem}`)));
    }
    const command = (value) => make("code", value);
    if (item.advice) {
      const note = make("p", `${item.advice.reasons.map((r) => say("area", r)).join(", ")} 변경이라 '${say("level", item.advice.level)}' 강도를 권합니다. `, "advice");
      if (item.advice.possible) {
        note.append("올리려면 명령을 실행하세요: ", command(`baton assurance --task ${item.task} --value ${item.advice.level}`));
        if (item.advice.validate) note.append(" 그다음 ", command(`baton validate --task ${item.task}`));
      } else note.append("이 Task에는 검토할 다른 공급자가 없어 새 Task로 등록해야 합니다.");
      box.append(note);
    }
    if (item.next_step) {
      const note = make("p", { validate: "빠진 확인을 받으려면 ", checkpoint: "관련 테스트를 돌리려면 ", edit: "작업 폴더에서 지적이나 검토를 막은 내용을 고친 뒤 ", new_task: "검토할 공급자가 남지 않았습니다. 새 Task로 등록하고 검토자를 따로 적어 주세요." }[item.next_step], "advice");
      if (item.next_step !== "new_task") note.append(command(`baton validate --task ${item.task}${item.next_step === "checkpoint" ? " --stage checkpoint" : ""}`),
        item.next_step === "checkpoint" ? " 명령을 실행하세요. 모델을 부르지 않습니다." : " 명령을 실행하세요. 검토 공급자의 모델을 부를 수 있습니다.");
      box.append(note);
    }
    box.append(answers(item, { task: item.task }));
    return box;
  }

  function pendingExperiment(item) {
    const box = make("article", null, "item");
    box.append(make("h3", `${item.experiment} (실험)`), make("p", say("reason", item.reason)), make("p", item.objective));
    const facts = [`실험 ${item.experiments_done}/${item.experiment_limit}회, 기준 ${number(item.baseline)}, 최고 ${item.best ? number(item.best.score) : "없음"}`];
    if (item.best && item.best.changed_files.length) facts.push(`바뀐 파일: ${item.best.changed_files.join(", ")}`);
    if (item.last) facts.push(`마지막 가설: ${item.last.hypothesis || "없음"}`);
    box.append(list(facts));
    if (item.last && item.last.talk) box.append(list(item.last.talk.map((t) => `${t.role === "critic" ? "반박자" : "제안자"}: ${say("cause", t.cause) || "읽을 수 없음"}. ${t.reason || ""}`)));
    box.append(answers(item, { experiment: item.experiment }));
    return box;
  }

  const checked = (run) => `${run.argv.join(" ")}: ${run.exit_code === 0 ? `통과 (${run.test_count}개)` : "통과하지 않음"}${run.write_limit === "off" ? ", 쓰기 제한 꺼짐" : ""}`;

  function groupBox(item, decide) {
    const box = make("article", null, "item");
    box.append(make("h3", `${item.group} (묶음)`));
    if (decide) box.append(make("p", `${say("reason", item.reason)}${item.where ? ` (${item.where})` : ""}`));
    box.append(make("p", item.objective));
    const facts = [`상태: ${item.paused ? "일시 정지" : say("state", item.status)}, 강도 ${say("level", item.assurance)}, AI 실행 ${item.runs}/${item.run_limit}회`];
    if (item.branch) facts.push(`브랜치: ${item.branch}${item.commit ? ` (${item.commit.slice(0, 10)})` : ""}`);
    if (item.stopped_tasks.length) facts.push(`결정이 필요한 Task: ${item.stopped_tasks.join(", ")}`);
    if (item.changed_file_count) facts.push(`바뀐 파일 ${item.changed_file_count}개: ${item.changed_files.join(", ")}${item.changed_file_count > item.changed_files.length ? ` 외 ${item.changed_file_count - item.changed_files.length}개` : ""}`);
    if (item.changed_tests.length) facts.push(`이 묶음이 고친 테스트: ${item.changed_tests.join(", ")}`);
    if (item.run_limit_after) facts.push(`승인하면 AI 실행 상한: ${item.run_limit_after}회`);
    if (item.changed_file_count) facts.push(`전체 변경 보기: git diff ${item.base.slice(0, 10)}..${item.branch}`);
    if (item.whole_review_impossible) facts.push("전체 변경이 80KB를 넘어 전체 검토를 할 수 없습니다");
    box.append(list(facts), ...lostTests(item));
    if (item.plan.length) {
      const wrap = make("div", null, "table-wrap");
      wrap.append(table(["Task", "먼저 끝나야 할 Task", "허용 경로", "검사", "AI와 검토자"], item.plan.map((task) => {
        const name = make("div", task.task); name.append(make("small", ` ${task.objective}`), list(task.acceptance_criteria));
        return [name, task.depends_on.join(", ") || "없음", task.allowed_paths.join(", "), list(task.checks.map((argv) => argv.join(" "))),
          `${task.role}: ${task.ai.join(" → ")}${task.reviewers.length ? ` / 검토 ${task.reviewers.join(", ")}` : ""}`];
      })));
      box.append(make("p", `계획 작성: ${item.plan_by === "person" ? "사람" : item.plan_by}. 묶음의 허용 경로: ${item.allowed_paths.join(", ")}${item.forbidden_paths.length ? `, 금지 경로: ${item.forbidden_paths.join(", ")}` : ""}`), wrap,
        make("p", "마지막에 한 번 더 돌릴 검사"), list(item.final_checks.map((argv) => argv.join(" "))));
      if (item.assurance !== "fast") box.append(make("p", item.whole_reviewers.length ? `전체 검토를 맡을 수 있는 AI: ${item.whole_reviewers.join(", ")}` : "작성하지 않는 AI가 남지 않으면 전체 검토 없이 끝날 수 있습니다", "muted"));
      if (item.cancels.length) box.append(make("p", `승인하면 취소되는 Task: ${item.cancels.join(", ")}`, "advice"));
    }
    if (item.tasks.length) {
      const wrap = make("div", null, "table-wrap");
      wrap.append(table(["Task", "상태", "작성", "테스트", "검토", "커밋"], item.tasks.map((task) => [task.task, `${say("state", task.state)}${task.reason ? `: ${say("reason", task.reason)}` : ""}`,
        `${task.authors.join(", ") || "없음"} (${task.attempt}회)`, task.tests_passed ? "통과" : "없음", task.review ? `${say("check", task.review)}${task.findings.length ? `, 지적 ${task.findings.length}건` : ""}` : "없음", task.commit ? task.commit.slice(0, 10) : "없음"])));
      box.append(wrap);
      const open = item.tasks.flatMap((task) => task.review === "passed" ? [] : task.findings.map((f) => `${task.task}: ${f.file}${f.line ? `:${f.line}` : ""} ${f.problem}`));
      if (open.length) box.append(make("p", "Task 검토에서 남은 지적"), list(open));
    }
    if (item.final) {
      box.append(make("p", `마지막 검사: ${say("check", item.final.checks_status)}${item.final.reason ? ` (${say("reason", item.final.reason)})` : ""}`), list(item.final.checks.map(checked)));
      if (item.final.output) box.append(make("pre", item.final.output));
      const review = item.final.review;
      if (review) box.append(make("p", review.reason === "no_independent_reviewer" ? "전체 검토 없음: 작성하지 않은 AI가 남지 않았습니다" : `전체 검토: ${say("check", review.status)}${review.reviewer_provider ? `, ${review.reviewer_provider}` : ""}${review.reason ? ` (${say("reason", review.reason)})` : ""}`),
        list((review.findings || []).map((f) => `${f.file}${f.line ? `:${f.line}` : ""} ${f.problem}`)));
    }
    if (decide) box.append(answers(item, { group: item.group }));
    return box;
  }

  function committed(commit) {
    if (commit.status === "committed") return `${commit.branch} 브랜치에 커밋됨`;
    return commit.status === "blocked" ? `커밋하지 못함 (${commit.error}), 변경은 작업 폴더에 있음` : "커밋할 변경 없음";
  }

  function when(seconds) { return seconds ? `, ${new Date(seconds * 1000).toLocaleString("ko-KR")} 재개 예정` : ""; }

  function taskRow(item) {
    const name = make("div", item.task); name.append(make("small", item.objective));
    const checks = [item.tests_passed ? "테스트 통과" : null, item.review ? `검토 ${say("check", item.review)}` : null, item.clean_check ? `새 폴더 ${say("check", item.clean_check)}` : null];
    return [name, `${say("state", item.state)}${when(item.resume_at)}${item.commit ? `, ${committed(item.commit)}` : ""}`, item.assurance ? say("level", item.assurance) : "지정 안 함",
      `${(item.authors.length ? item.authors : item.providers).join(", ")} (${item.attempt}/${item.max_attempts})${item.step ? `, 단계 ${item.step.join("/")}` : ""}`, checks.filter(Boolean).join(", ") || "없음", `${tokens(item.usage)}${item.usage_incomplete ? " (일부 기록 실패)" : ""}`];
  }

  function experiment(item) {
    const box = make("article", null, "item");
    box.append(make("h3", item.experiment), make("p", item.objective),
      list([`상태: ${say("state", item.status)}${when(item.resume_at)}`, `${item.metric.name}: ${item.metric.direction === "max" ? "높을수록" : "낮을수록"} 좋음, 잡음 ${number(item.metric.noise)}`,
        `기준 ${number(item.baseline)}, 최고 ${item.best ? number(item.best.score) : "없음"}, 실험 ${item.experiments_done}/${item.experiment_limit}회`, `토큰: ${tokens(item.usage)}`]));
    if (item.nodes.length) {
      const wrap = make("div", null, "table-wrap");
      wrap.append(table(["번호", "가설", "점수", "결과", "원인"], item.nodes.map((n) => [String(n.n), (n.hypothesis || "없음") + (n.write_limit === "off" ? " (쓰기 제한 꺼짐)" : ""), make("span", number(n.score), "number"),
        make("span", n.outcome === "kept" ? "남김" : "버림", n.outcome === "kept" ? "kept" : ""), say("cause", n.cause) || n.error || "정하지 못함"])));
      box.append(wrap);
    }
    return box;
  }

  const fill = (id, nodes, empty) => place(id).replaceChildren(...(nodes.length ? nodes : [make("p", empty, "muted")]));

  async function load(quiet) {
    if (armed || busy) return;
    busy = true;
    try {
      const data = await request("api/state");
      if (armed) return;
      place("by").textContent = data.by;
      fill("inbox", [...data.pending.map(pendingTask), ...data.pending_experiments.map(pendingExperiment), ...data.groups.filter((item) => item.reason).map((item) => groupBox(item, true))], "지금 결정할 일이 없습니다.");
      const quiet_groups = data.groups.filter((item) => !item.reason);
      place("groups-section").hidden = !quiet_groups.length;
      fill("groups", quiet_groups.map((item) => groupBox(item, false)), "");
      const collected = new Set(data.groups.filter((item) => item.status !== "completed").flatMap((item) => item.tasks).filter((task) => task.state === "COLLECTED").map((task) => task.task));
      const rows = data.tasks.length ? [table(["Task", "상태", "강도", "공급자", "확인", "토큰"], data.tasks.map((task) => taskRow(collected.has(task.task) ? { ...task, state: "COLLECTED" } : task)))] : [];
      if (data.tasks_hidden) rows.push(make("p", `${data.tasks_hidden}개는 표시하지 않았습니다.`, "muted"));
      fill("tasks", rows, "등록된 Task가 없습니다.");
      fill("experiments", data.experiments.map(experiment), "등록된 실험이 없습니다.");
      if (!quiet) showMessage(`${new Date().toLocaleTimeString("ko-KR")} 기준`);
    } catch (error) { showMessage(say("reason", error.message), "error-text"); }
    finally { busy = false; }
  }

  place("refresh").addEventListener("click", () => { if (armed) armed(); load(false); });
  setInterval(() => { if (!document.hidden) load(true); }, 10000);
  load(false);
})();
