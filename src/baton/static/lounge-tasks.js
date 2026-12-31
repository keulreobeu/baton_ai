"use strict";
// Hand one Task to the queue and open the worker (LOUNGE-WORK-001 AC-04 and AC-05).
(function () {
  const lounge = window.batonLounge;
  const words = window.batonWords;
  const $ = (id) => document.getElementById(id);
  const { item, say, call, reason, base } = lounge;
  const INPUTS = ["task-prompt", "task-goal", "task-paths", "task-checks", "task-author", "task-reviewer", "task-assurance"];
  let options = null;
  let plan = null;
  let worker = null;

  Object.assign(lounge.MESSAGES, {
    task_invalid: "작업 내용을 다시 확인해 주세요.",
    task_goal_required: "할 일을 고르거나 목표를 적어 주세요.",
    task_ai_required: "맡을 AI나 역할을 하나 골라 주세요.",
    task_paths_required: "바꿔도 되는 파일이나 폴더를 적어 주세요.",
    task_checks_required: "끝난 뒤 돌릴 검사를 적어 주세요.",
    task_check_unreadable: "검사 명령을 읽을 수 없습니다. 따옴표를 확인하고 경로는 /로 적어 주세요.",
    task_plan_changed: "확인한 뒤 내용이나 프롬프트 파일이 바뀌어 맡기지 않았습니다. 다시 확인하세요.",
    task_id_conflict: "같은 이름의 다른 작업이 이미 있습니다.",
    prompt_not_found: "프롬프트 파일이 없습니다. 목록을 새로 읽어 주세요.",
    prompt_too_large: "프롬프트 파일이 32KB를 넘습니다.",
    prompt_unreadable: "프롬프트 파일을 읽을 수 없습니다. UTF-8로 저장했는지 확인하세요.",
    unsafe_payload: "비밀값처럼 보이는 내용이 있어 맡기지 않았습니다.",
    validation_command_not_allowed: "검사는 python -m unittest, pytest, compileall과 git diff --check만 쓸 수 있습니다.",
    unsafe_validation_arguments: "검사 명령에 쓸 수 없는 옵션이 있습니다.",
    review_requires_another_provider: "검토는 작성한 AI와 다른 AI가 해야 합니다.",
    fast_excludes_review_providers: "빠름 강도에서는 검토할 AI를 고르지 않습니다.",
    worker_already_running: "이미 켜져 있습니다. 그 창에서 계속 실행합니다.",
    worker_starting: "방금 새 창을 열었습니다. 켜질 때까지 잠시 기다려 주세요.",
    task_path_is_link: "링크는 바꿔도 되는 경로로 쓸 수 없습니다. 실제 경로를 적어 주세요.",
    worker_count_invalid: "동시에 돌릴 수를 다시 골라 주세요.",
    worker_plan_changed: "확인한 뒤 설정이 바뀌어 켜지 않았습니다. 다시 확인하세요.",
    routing_support_missing: "배정표의 지원 목록이 없어 역할로 맡길 수 없습니다. AI를 직접 고르세요.",
  });

  function option(value, label) {
    const node = item("option", "", label);
    node.value = value;
    return node;
  }

  function fill(id, entries) {
    const before = $(id).value;
    $(id).replaceChildren(...entries.map(([value, label]) => option(value, label)));
    $(id).value = entries.some(([value]) => value === before) ? before : entries[0][0];
  }

  const byRole = () => $("task-author").value.startsWith("role:");

  function drop() {
    plan = null;
    $("task-plan").hidden = true;
    $("task-facts").replaceChildren();
    $("task-objective").textContent = "";
  }

  function dropWorker() {
    worker = null;
    $("worker-plan").hidden = true;
    $("worker-facts").replaceChildren();
  }

  function settle() {
    drop();
    $("task-goal").hidden = $("task-prompt").value !== "";
    $("task-reviewer").disabled = byRole() || $("task-assurance").value === "fast";
  }

  function showWorker(on) {
    $("worker-state").textContent = on ? "켜져 있습니다. 대기열의 작업을 차례로 실행합니다. 끄려면 그 창에서 Ctrl+C를 누르세요."
      : "동시 실행 창이 꺼져 있습니다. 대기열에 올린 작업은 켤 때까지 기다립니다. 직접 켠 'baton worker'(한 건씩)는 여기에 보이지 않습니다.";
    $("worker-start").hidden = on;
  }

  async function load() {
    drop();
    dropWorker();
    options = null;
    $("task-preview").disabled = true;
    const project = lounge.current();
    if (!project) { $("task-about").textContent = "먼저 홈에서 프로젝트를 고르세요."; $("worker-start").hidden = true; return; }
    const data = await lounge.api("GET", base(project) + "/task-options");
    if (!data || lounge.stopped() || project !== lounge.current()) return;
    options = data;
    $("task-about").textContent = project.name + "에 맡깁니다. " + (data.prompts.length ? "" : "자주 쓰는 일은 " + data.folder + " 폴더에 .md 파일로 두면 여기에 나옵니다.");
    fill("task-prompt", [["", "목표 직접 쓰기"], ...data.prompts.map((name) => [name, name.replace(/\.md$/i, "")])]);
    fill("task-author", [...data.ais.map((name) => [name, name]), ...data.roles.map((row) => ["role:" + row.role, "배정표에 맡기기: " + row.label])]);
    fill("task-reviewer", [["", "자동 (작성하지 않은 AI)"], ...data.ais.map((name) => [name, name])]);
    fill("task-assurance", ["standard", "fast", "strict"].map((name) => [name, words.level[name]]));
    fill("worker-count", Array.from({ length: data.most - 1 }, (_, i) => [String(i + 2), String(i + 2)]));
    showWorker(data.worker);
    settle();
    $("task-preview").disabled = false;
  }

  function request() {
    const author = $("task-author").value;
    const assurance = $("task-assurance").value;
    const body = { paths: $("task-paths").value, checks: $("task-checks").value, assurance };
    if ($("task-prompt").value) body.prompt = $("task-prompt").value; else body.goal = $("task-goal").value;
    if (byRole()) body.role = author.slice(5);
    else {
      body.ai = author;
      // The author never reviews its own change, so "automatic" names the others.
      const other = $("task-reviewer").value || options.ais.find((name) => name !== author);
      if (assurance !== "fast" && other) body.reviewer = other;
    }
    return body;
  }

  const ai = (row) => row.provider + (row.model ? " " + row.model : "") + (row.effort ? " " + row.effort : "");

  async function preview() {
    drop();
    const project = lounge.current();
    if (!options || !project) return;
    const body = request();
    const result = await call("POST", base(project) + "/task-preview", body);
    if (lounge.stopped() || project !== lounge.current()) return;
    if (!result.ok) { if (result.code !== "network") say(reason(result.code)); return; }
    say("");
    const task = result.data.task;
    plan = { project, body: { ...body, task_id: task.task_id, revision: result.data.revision, confirmation: result.data.confirmation } };
    $("task-facts").replaceChildren(...[
      "이름: " + task.task_id + (task.prompt ? " (프롬프트 " + task.prompt + ")" : ""),
      "작성: " + task.authors.map(ai).join(" 다음 ") + ", 최대 " + task.attempts + "회",
      "검토: " + (task.reviewers.length ? task.reviewers.map(ai).join(" 다음 ") : "없음"),
      "검증 강도: " + (task.assurance ? words.level[task.assurance] : "지정 안 함"),
      "바꿔도 되는 곳: " + task.paths.join(", "),
      "검사: " + task.checks.join(" / "),
      "끝나면 보고함에서 승인을 기다립니다. 병합은 직접 합니다.",
    ].map((text) => item("li", "", text)));
    $("task-objective").textContent = task.objective;
    $("task-plan").hidden = false;
  }

  async function add() {
    const target = plan;
    if (!target) return;
    $("task-add").disabled = true;
    const result = await call("POST", base(target.project) + "/task", target.body);
    $("task-add").disabled = false;
    if (lounge.stopped()) return;
    // A lost answer keeps the plan: sending the same approval again returns the first result.
    if (result.code === "network") return;
    drop();
    if (!result.ok) { say(reason(result.code)); return; }
    $("task-goal").value = "";
    showWorker(result.data.worker);
    say(result.data.task + ": 대기열에 올렸습니다. " + (result.data.worker ? "켜 둔 창이 차례로 실행합니다." : "실행하려면 아래에서 작업 실행을 켜세요."));
  }

  async function previewWorker() {
    dropWorker();
    const project = lounge.current();
    if (!project || !options) return;
    const body = { parallel: Number($("worker-count").value) };
    const result = await call("POST", base(project) + "/worker-preview", body);
    if (lounge.stopped() || project !== lounge.current()) return;
    if (!result.ok) { if (result.code === "worker_already_running") showWorker(true); if (result.code !== "network") say(reason(result.code)); return; }
    const shown = result.data.worker;
    worker = { project, body: { ...body, revision: result.data.revision, confirmation: result.data.confirmation } };
    $("worker-facts").replaceChildren(...[
      "대기 중인 작업 " + shown.queued + "건을 최대 " + shown.parallel + "건씩 함께 실행합니다.",
      "쓰일 수 있는 AI: " + shown.ais.join(", ") + ". 사용량은 각 구독 한도에서 나갑니다.",
      "폴더: " + shown.folder + ", 명령: " + shown.command,
      "라운지를 닫아도 계속 실행합니다. 끄려면 그 창에서 Ctrl+C를 누르세요.",
    ].map((text) => item("li", "", text)));
    $("worker-plan").hidden = false;
  }

  async function openWorker() {
    const target = worker;
    if (!target) return;
    dropWorker();
    const result = await call("POST", base(target.project) + "/worker", target.body);
    if (lounge.stopped()) return;
    if (result.ok) {
      $("worker-start").hidden = true;
      $("worker-state").textContent = "새 창에서 켜는 중입니다.";
      say("새 창에서 켰습니다. 잠시 뒤 홈에서 켜짐으로 보입니다.");
    } else if (result.code !== "network") say(reason(result.code));
  }

  lounge.opened.tasks = load;
  for (const id of INPUTS) $(id).addEventListener(id.endsWith("goal") || id.endsWith("paths") || id.endsWith("checks") ? "input" : "change", settle);
  $("task-preview").addEventListener("click", preview);
  $("task-add").addEventListener("click", add);
  $("task-cancel").addEventListener("click", drop);
  $("worker-preview").addEventListener("click", previewWorker);
  $("worker-open").addEventListener("click", openWorker);
  $("worker-cancel").addEventListener("click", dropWorker);
  lounge.onStop(() => {
    options = null;
    drop();
    dropWorker();
    for (const id of ["task-goal", "task-paths", "task-checks"]) $(id).value = "";
    for (const id of ["task-prompt", "task-author", "task-reviewer"]) $(id).replaceChildren();
    for (const id of ["task-about", "worker-state"]) $(id).textContent = "";
  });
})();
