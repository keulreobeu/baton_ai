"use strict";
// The menu and the report box (LOUNGE-WORK-001 AC-01, AC-03). The home page is in lounge-home.js.
// Every value comes from the server and goes in as text; an unread value is shown as unknown, never as 0.
(function () {
  const lounge = window.batonLounge;
  const words = window.batonWords;
  const $ = (id) => document.getElementById(id);
  const { item, button, say, call } = lounge;
  const VIEWS = ["home", "report", "tasks", "session", "chats", "skills", "settings"];
  const opened = {};  // view -> what to load when it opens
  let projects = [];
  let current = null;  // the selected active project
  let shown = null;
  let armed = null;  // the task whose answer waits for its second click

  Object.assign(lounge.MESSAGES, {
    answer_name_required: "먼저 답을 기록할 이름을 저장하세요.",
    answer_name_invalid: "이름은 글자(한글 포함), 숫자, -, _만 100자까지 쓸 수 있습니다. 띄어쓰기는 쓸 수 없습니다.",
    console_unsupported: "새 창 열기는 Windows에서만 됩니다.",
    console_failed: "새 창을 열지 못했습니다.",
    keys_unavailable: "키 관리를 열지 못했습니다. 콘솔에서 baton credentials를 실행하면 이유가 보입니다.",
    credentials_extra_required: "키 관리에 필요한 암호화 패키지가 없습니다. SETUP.md의 라운지 준비 1단계대로 credentials를 넣어 다시 설치하세요.",
    storage_unavailable: "작업 기록을 읽지 못했습니다. 잠시 뒤 다시 시도하세요.",
    record_unavailable: "작업 기록을 읽지 못했습니다.",
  });

  const word = (kind, value) => (value === null || value === undefined ? "알 수 없음" : words[kind][value] || String(value));
  const reason = (code) => lounge.MESSAGES[code] || words.reason[code] || "요청을 처리하지 못했습니다. (" + code + ")";
  const when = (seconds) => (seconds ? ", " + new Date(seconds * 1000).toLocaleString("ko-KR") + " 재개 예정" : "");
  const base = (project) => "/api/projects/" + encodeURIComponent(project.project_id);

  // LOST-TESTS-001: tests that the change took away. A warning only.
  const lostTests = (entry) => (entry.lost_tests ? ["주의: " + entry.lost_tests.message, ...entry.lost_tests.lines] : []);

  function facts(values) {
    const list = item("ul", "facts");
    for (const value of values.filter(Boolean)) list.append(item("li", "", value));
    return list;
  }

  async function show(view) {
    if (lounge.stopped()) return;
    shown = view;
    armed = null;
    for (const name of VIEWS) {
      $("view-" + name).hidden = name !== view;
      $("menu-" + name).ariaPressed = String(name === view);
    }
    say("");
    if (opened[view]) await opened[view]();
  }

  // --- AC-03 report box ---------------------------------------------------------------------
  // `actions(project, entry, task)` hooks let another page add its buttons to an item.
  const extras = [];

  function answers(entry, subject, task, project) {
    const box = item("div", "row");
    const meaning = (name) => entry.answers[name];
    const start = () => {
      const nodes = Object.keys(entry.answers).map((name) => button(words.answer[name] || meaning(name), () => confirm(name)));
      for (const extra of extras) nodes.push(...extra(project, entry, task));
      box.replaceChildren(...nodes);
      for (const code of Object.values(entry.unavailable)) box.append(item("p", "muted", reason(code)));
    };
    const confirm = (name) => {
      armed = entry;
      const field = name === "answer" ? item("textarea") : null;
      if (field) { field.rows = 3; field.maxLength = 2000; field.ariaLabel = "질문에 대한 답"; }
      const yes = button((words.answer[name] || name) + " 확정", async () => {
        if (field && !field.value.trim()) { say(reason("answer_text_required")); return; }
        yes.disabled = no.disabled = true;
        const body = { ...subject, answer: name, token: entry.token, ...(field ? { text: field.value } : {}) };
        const result = await call("POST", base(project) + "/answer", body);
        if (lounge.stopped()) return;
        armed = null;
        await loadReport();
        if (result.ok) say(done(result.data, name)); else if (result.code !== "network") say(reason(result.code));
      }, "primary");
      const no = button("그만두기", () => { armed = null; start(); });
      box.replaceChildren(item("p", "", meaning(name) + ": 확정할까요?"), ...(field ? [field] : []), yes, no);
    };
    start();
    return box;
  }

  function done(data, name) {
    const subject = (data.task || data.experiment || data.group) + ": " + (words.answer[name] || name) + " 처리했습니다.";
    if (!data.commit) return subject;
    return subject + (data.commit.status === "committed" ? " " + data.commit.branch + " 브랜치에 커밋했습니다. 병합은 직접 하세요."
      : data.commit.error ? " 커밋은 하지 못했습니다: " + reason(data.commit.error) : "");
  }

  function failedChecks(entry) {
    return (entry.checks || []).filter((check) => check.exit_code !== 0).map((check) => "통과하지 못한 검사: "
      + (check.argv || []).join(" ") + " (종료 코드 " + (check.exit_code === null ? "알 수 없음" : check.exit_code) + ")");
  }

  function taskCard(entry, task, project) {
    const card = item("article", "card");
    card.append(item("h2", "", entry.task), item("p", "", word("reason", entry.reason)), item("p", "muted", entry.objective));
    if (entry.question) card.append(item("p", "", "질문: " + entry.question));
    const review = entry.auto_review;
    card.append(facts([
      "상태: " + word("state", entry.state) + ", 시도 " + entry.attempt + "/" + entry.max_attempts,
      entry.reason === "skills_not_approved" && entry.provider_check && "승인이 필요한 스킬: " + entry.provider_check,
      task && "작성한 AI: " + (task.authors.length ? task.authors : task.providers).join(", ") + (task.step ? ", 단계 " + task.step.join("/") : ""),
      "테스트: " + (entry.validation_passed ? "통과" : "통과하지 않음"),
      ...lostTests(entry),
      ...failedChecks(entry),
      review && "교차 검토: " + word("check", review.status) + (review.reviewer_provider ? " (" + review.reviewer_provider + ")" : "")
        + (review.reason ? ", " + reason(review.reason) : ""),
      ...((review && review.findings) || []).map((f) => "검토 지적: " + f.file + (f.line ? ":" + f.line : "") + " " + f.problem),
      entry.clean_check && "새 폴더 확인: " + word("check", entry.clean_check.status),
      entry.changed_files === null ? "바뀐 파일: 알 수 없음"
        : "바뀐 파일 " + entry.changed_file_count + "개" + (entry.changed_files.length ? ": " + entry.changed_files.join(", ") : ""),
      entry.next_step === "new_task" ? "검토할 AI가 남지 않았습니다. 새 작업으로 맡기고 검토자를 따로 적으세요."
        : entry.next_step ? "다음에 할 일: baton validate --task " + entry.task + (entry.next_step === "checkpoint" ? " --stage checkpoint" : "") : null,
    ]), answers(entry, { task: entry.task }, task, project));
    return card;
  }

  function experimentCard(entry, project) {
    const card = item("article", "card");
    card.append(item("h2", "", entry.experiment + " (실험)"), item("p", "", word("reason", entry.reason)), item("p", "muted", entry.objective),
      facts(["실험 " + entry.experiments_done + "/" + entry.experiment_limit + "회",
        "가장 좋은 점수: " + (entry.best ? entry.best.score : "없음"),
        entry.last && "마지막 가설: " + (entry.last.hypothesis || "알 수 없음")]),
      answers(entry, { experiment: entry.experiment }, null, project));
    return card;
  }

  // One goal split into Tasks (PARALLEL-001): enough of the plan or the result to decide about it.
  function groupCard(entry, project) {
    const card = item("article", "card");
    const run = (check) => check.argv.join(" ") + ": " + (check.exit_code === 0 ? "통과" : "통과하지 않음");
    const review = entry.final && entry.final.review;
    card.append(item("h2", "", entry.group + " (묶음)"), item("p", "", word("reason", entry.reason) + (entry.where ? " (" + entry.where + ")" : "")),
      item("p", "muted", entry.objective), facts([
        "상태: " + (entry.paused ? "일시 정지" : word("state", entry.status)) + ", AI 실행 " + entry.runs + "/" + entry.run_limit + "회",
        ...entry.plan.map((task) => "나눈 작업 " + task.task + ": " + task.objective + " / 완료 기준: " + task.acceptance_criteria.join(", ")
          + " / 먼저 끝나야 할 작업: " + (task.depends_on.join(", ") || "없음") + " / 경로: " + task.allowed_paths.join(", ")
          + " / 검사: " + task.checks.map((argv) => argv.join(" ")).join(", ") + " / AI: " + task.ai.join(" → ")
          + (task.reviewers.length ? " / 검토: " + task.reviewers.join(", ") : "")),
        entry.plan.length && "마지막에 한 번 더 돌릴 검사: " + entry.final_checks.map((argv) => argv.join(" ")).join(", "),
        entry.run_limit_after && "승인하면 AI 실행 상한: " + entry.run_limit_after + "회",
        entry.cancels.length && "승인하면 취소되는 작업: " + entry.cancels.join(", "),
        entry.stopped_tasks.length && "결정이 필요한 작업: " + entry.stopped_tasks.join(", "),
        ...entry.tasks.map((task) => task.task + ": " + word("state", task.state) + ", 테스트 " + (task.tests_passed ? "통과" : "없음")
          + ", 검토 " + (task.review ? word("check", task.review) : "없음")),
        ...entry.tasks.flatMap((task) => (task.review === "passed" ? [] : task.findings.map((f) => task.task + " 검토 지적: " + f.file + " " + f.problem))),
        entry.changed_file_count && "바뀐 파일 " + entry.changed_file_count + "개: " + entry.changed_files.join(", "),
        entry.changed_tests.length && "고친 테스트: " + entry.changed_tests.join(", "),
        ...lostTests(entry),
        entry.branch && "브랜치: " + entry.branch,
        entry.whole_review_impossible && "전체 변경이 너무 커서 전체 검토를 할 수 없습니다",
        ...(entry.final ? entry.final.checks.map((check) => "마지막 검사 " + run(check)) : []),
        review && "전체 검토: " + (review.reason === "no_independent_reviewer" ? "작성하지 않은 AI가 남지 않아 하지 않음" : word("check", review.status)),
        ...((review && review.findings) || []).map((f) => "전체 검토 지적: " + f.file + " " + f.problem),
      ]), answers(entry, { group: entry.group }, null, project));
    return card;
  }

  function taskLine(task) {
    return item("li", "", task.task + ": " + word("state", task.state) + when(task.resume_at) + (task.running ? ", 실행 중" : "")
      + ", 시도 " + task.attempt + "/" + task.max_attempts);
  }

  function clearReport(text) {
    $("report-title").textContent = text;
    $("report-items").replaceChildren();
    $("report-tasks").replaceChildren();
    $("name-form").hidden = true;
    $("report-skills").hidden = true;
  }

  async function loadReport(timer) {
    const project = current;
    if (!project) { clearReport("먼저 홈에서 프로젝트를 고르세요"); return; }
    const result = await call("GET", base(project) + "/report");
    if (lounge.stopped() || project !== current || (timer === true && armed)) return;  // an answer is being given
    if (!result.ok) { clearReport("보고함을 읽지 못했습니다"); if (result.code !== "network") say(reason(result.code)); return; }
    const data = result.data;
    $("report-skills").hidden = !data.skills;
    $("report-skills-open").textContent = "승인을 기다리는 스킬 " + data.skills + "건 보기";
    if (data.record === "none") { clearReport(project.name + ": 맡긴 작업이 아직 없습니다"); $("report-skills").hidden = !data.skills; return; }
    const groups = data.groups.filter((entry) => entry.reason);
    const entries = data.pending.length + data.pending_experiments.length + groups.length;
    $("report-title").textContent = project.name + (entries ? ": 결정할 일 " + entries + "건" : ": 결정할 일이 없습니다");
    $("name-form").hidden = Boolean(data.by) || entries === 0;
    const tasks = new Map(data.tasks.map((task) => [task.task, task]));
    $("report-items").replaceChildren(...data.pending.map((entry) => taskCard(entry, tasks.get(entry.task), project)),
      ...data.pending_experiments.map((entry) => experimentCard(entry, project)),
      ...groups.map((entry) => groupCard(entry, project)));
    $("report-tasks").replaceChildren(...data.tasks.map(taskLine));
    if (data.tasks_hidden) $("report-tasks").append(item("li", "muted", data.tasks_hidden + "건은 표시하지 않았습니다."));
  }

  // --- start --------------------------------------------------------------------------------
  opened.report = loadReport;
  for (const name of VIEWS) $("menu-" + name).addEventListener("click", () => show(name));
  // The key page starts with the lounge; asking again gives the same page or a new one when it ended.
  async function openKeys() {
    say("키 관리를 여는 중입니다.");
    const page = await lounge.api("POST", "/api/keys", {});
    if (page) window.location.assign(page.url);
  }
  $("menu-keys").addEventListener("click", openKeys);
  $("report-skills-open").addEventListener("click", () => show("skills"));
  $("report-refresh").addEventListener("click", () => { armed = null; return loadReport(); });
  $("name-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (await lounge.api("POST", "/api/answer-name", { name: $("answer-name").value.trim() })) {
      $("name-form").hidden = true;
      say("이름을 저장했습니다.");
    }
  });
  lounge.onProjects(async (data) => {
    projects = data.projects;
    current = projects.find((p) => p.project_id === data.settings.last_selected && p.state === "active") || null;
    if (shown === null) { $("menu").hidden = false;
      call("POST", "/api/keys", {});  // a failure is told when the page is opened
      const asked = (window.location.hash || "").slice(1);  // the menu of the key page leads to one view
      if (asked) window.history.replaceState(null, "", "/");
      await show(VIEWS.includes(asked) ? asked : projects.length ? "home" : "settings");
    }
  });
  lounge.onStop(() => {
    projects = [];
    current = null;
    armed = null;
    $("menu").hidden = true;
    clearReport("");
    $("answer-name").value = "";
  });
  // An unattended page stops asking, so that the session still ends after its idle time.
  let touched = Date.now();
  for (const name of ["pointerdown", "keydown"]) document.addEventListener(name, () => { touched = Date.now(); });
  setInterval(() => {
    if (lounge.stopped() || document.hidden || armed || Date.now() - touched > 10 * 60000) return;
    if (shown === "home") opened.home(); else if (shown === "report") loadReport(true);
  }, 15000);

  Object.assign(lounge, { VIEWS, opened, show, openKeys, facts, reason, base, extras, current: () => current, reload: () => (shown ? opened[shown]?.() : null) });
})();
