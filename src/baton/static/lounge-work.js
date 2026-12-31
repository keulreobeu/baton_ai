"use strict";
// The menu, the home page and the report box (LOUNGE-WORK-001 AC-01 to AC-03).
// Every value comes from the server and goes in as text; an unread value is shown as unknown, never as 0.
(function () {
  const lounge = window.batonLounge;
  const words = window.batonWords;
  const $ = (id) => document.getElementById(id);
  const { item, button, say, call } = lounge;
  const VIEWS = ["home", "report", "tasks", "session", "settings"];
  const opened = {};  // view -> what to load when it opens
  let projects = [];
  let current = null;  // the selected active project
  let shown = null;
  let armed = null;  // the task whose answer waits for its second click

  Object.assign(lounge.MESSAGES, {
    answer_name_required: "먼저 답을 기록할 이름을 저장하세요.",
    answer_name_invalid: "이름은 영문, 숫자, -, _만 100자까지 쓸 수 있습니다.",
    console_unsupported: "새 창 열기는 Windows에서만 됩니다.",
    console_failed: "새 창을 열지 못했습니다.",
    keys_unavailable: "키 관리를 열지 못했습니다. 콘솔에서 baton credentials를 실행하면 이유가 보입니다.",
    credentials_extra_required: "키 관리에 필요한 암호화 패키지가 없습니다. SETUP.md의 라운지 준비 1단계대로 credentials를 넣어 다시 설치하세요.",
    storage_unavailable: "작업 기록을 읽지 못했습니다. 잠시 뒤 다시 시도하세요.",
    record_unavailable: "작업 기록을 읽지 못했습니다.",
  });

  const word = (kind, value) => (value === null || value === undefined ? "알 수 없음" : words[kind][value] || String(value));
  const reason = (code) => lounge.MESSAGES[code] || words.reason[code] || "요청을 처리하지 못했습니다. (" + code + ")";
  const count = (value) => (typeof value === "number" ? value + "건" : "알 수 없음");
  const when = (seconds) => (seconds ? ", " + new Date(seconds * 1000).toLocaleString("ko-KR") + " 재개 예정" : "");
  const base = (project) => "/api/projects/" + encodeURIComponent(project.project_id);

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

  // --- AC-02 home ---------------------------------------------------------------------------
  function counts(pairs) {
    const list = item("dl", "counts");
    for (const [name, value] of pairs) {
      const pair = item("div");
      pair.append(item("dt", "", name), item("dd", "", value));
      list.append(pair);
    }
    return list;
  }

  function homeCard(row) {
    const card = item("article", "card" + (row.decisions ? " waiting" : ""));
    card.append(item("h2", "", row.name), item("p", "muted", row.path));
    if (row.record === "none") card.append(item("p", "", "기록 없음: BATON으로 맡긴 작업이 아직 없습니다."));
    else if (row.record === "unreadable") card.append(item("p", "readonly", "작업 기록을 읽지 못해 상태를 알 수 없습니다."));
    else if (row.record === "inactive") card.append(item("p", "readonly", (lounge.STATE_LABELS[row.state] || row.state) + ": 설정에서 다시 연결하세요."));
    else {
      card.append(counts([["결정할 일", count(row.decisions)], ["실행 중", count(row.running)], ["실행 대기", count(row.queued)],
        ["동시 실행 창", row.worker ? "켜짐" : "꺼짐"]]));
    }
    if (row.record !== "inactive") {
      const go = button(row.decisions ? "보고 " + row.decisions + "건 보기" : "열기", async () => {
        const picked = await lounge.select(row.project_id);
        // Never the box of the project that was open before.
        if (picked && current && current.project_id === row.project_id) await show("report");
      }, row.decisions ? "primary" : "");
      card.append(go);
    }
    return card;
  }

  async function loadHome() {
    const result = await call("GET", "/api/overview");
    if (lounge.stopped() || !result.ok) { if (!result.ok && result.code !== "network") say(reason(result.code)); return; }
    const rows = result.data.projects;
    const known = rows.filter((row) => typeof row.decisions === "number");
    const total = known.reduce((sum, row) => sum + row.decisions, 0);
    const unread = rows.filter((row) => row.record === "unreadable").length;
    $("home-title").textContent = (total ? "결정할 일이 " + total + "건 있습니다" : "결정할 일이 없습니다")
      + (unread ? " (읽지 못한 프로젝트 " + unread + "개 제외)" : "");
    $("home-projects").replaceChildren(...rows.map(homeCard));
    $("home-empty").hidden = rows.length !== 0;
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
      task && "작성한 AI: " + (task.authors.length ? task.authors : task.providers).join(", ") + (task.step ? ", 단계 " + task.step.join("/") : ""),
      "테스트: " + (entry.validation_passed ? "통과" : "통과하지 않음"),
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
  }

  async function loadReport(timer) {
    const project = current;
    if (!project) { clearReport("먼저 홈에서 프로젝트를 고르세요"); return; }
    const result = await call("GET", base(project) + "/report");
    if (lounge.stopped() || project !== current || (timer === true && armed)) return;  // an answer is being given
    if (!result.ok) { clearReport("보고함을 읽지 못했습니다"); if (result.code !== "network") say(reason(result.code)); return; }
    const data = result.data;
    if (data.record === "none") { clearReport(project.name + ": 맡긴 작업이 아직 없습니다"); return; }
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
  opened.home = loadHome;
  opened.report = loadReport;
  for (const name of VIEWS) $("menu-" + name).addEventListener("click", () => show(name));
  $("menu-keys").addEventListener("click", async () => {
    say("키 관리를 여는 중입니다.");
    const page = await lounge.api("POST", "/api/keys", {});
    if (page) window.location.assign(page.url);
  });
  $("home-refresh").addEventListener("click", loadHome);
  $("home-connect").addEventListener("click", () => show("settings"));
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
    $("home-title").textContent = "";
    $("home-projects").replaceChildren();
    $("answer-name").value = "";
  });
  // An unattended page stops asking, so that the session still ends after its idle time.
  let touched = Date.now();
  for (const name of ["pointerdown", "keydown"]) document.addEventListener(name, () => { touched = Date.now(); });
  setInterval(() => {
    if (lounge.stopped() || document.hidden || armed || Date.now() - touched > 10 * 60000) return;
    if (shown === "home") loadHome(); else if (shown === "report") loadReport(true);
  }, 15000);

  Object.assign(lounge, { VIEWS, opened, show, facts, reason, base, extras, current: () => current, reload: () => (shown ? opened[shown]?.() : null) });
})();
