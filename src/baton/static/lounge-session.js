"use strict";
// A new AI session in a window of its own (LOUNGE-WORK-001 AC-06 and AC-07).
// The page shows exactly what will be opened; the conversation never comes back here.
(function () {
  const lounge = window.batonLounge;
  const $ = (id) => document.getElementById(id);
  const { item, button, say, call, reason, base } = lounge;
  const WITHOUT_TASK = ["new", "research", "models"];  // purposes that start without a Task
  let options = null;  // of the project that is open
  let task = null;  // {name, project} of the Task the session is about, or null
  let plan = null;

  Object.assign(lounge.MESSAGES, {
    session_invalid: "세션 내용을 다시 골라 주세요.",
    session_model_invalid: "쓸 수 없는 모델이나 사고 수준입니다.",
    session_memo_too_long: "메모는 4,000자까지 쓸 수 있습니다.",
    session_memo_required: "메모를 적어 주세요. 결정 전달에는 결정을, 리서치에는 주제를, 모델 조사에는 모델과 일의 종류를 적습니다.",
    session_memo_sensitive: "비밀값처럼 보이는 내용이 있어 열지 않았습니다. 메모에서 지워 주세요.",
    session_task_running: "이 작업은 실행 중이라 이어서 할 수 없습니다. 멈춘 뒤 다시 여세요.",
    session_no_workspace: "이 작업의 작업 폴더가 없어 이어서 할 수 없습니다.",
    session_plan_changed: "확인한 뒤 작업 상태가 바뀌어 열지 않았습니다. 내용을 다시 확인하세요.",
    session_check_failed: "로그인 상태를 확인하지 못해 열지 않았습니다.",
    session_folder_is_link: "인계 파일을 둘 폴더가 링크라서 쓰지 않았습니다.",
    session_handoff_failed: "인계 파일을 쓰지 못했습니다.",
    session_billing_path_blocked: "구독 밖으로 과금될 수 있는 설정이 있어 열지 않았습니다.",
    session_provider_policy_blocked: "작업 폴더 밖까지 허용하는 CLI 설정이 있어 열지 않았습니다.",
    session_login_status_unverified: "구독 로그인을 확인하지 못해 열지 않았습니다.",
    session_auth: "이 AI의 CLI에서 먼저 로그인하세요.",
    session_provider_disabled_by_settings: "이 프로젝트 설정에서 꺼 둔 AI입니다.",
    session_skills_not_approved: "승인하지 않았거나 바뀐 스킬이 있어 열지 않았습니다. 메뉴의 스킬에서 확인하세요.",
    session_provider_unavailable: "이 AI의 CLI가 설치되어 있지 않습니다.",
  });

  function option(value, label) {
    const node = item("option", "", label);
    node.value = value;
    return node;
  }

  const chosen = () => options.ais.find((row) => row.ai === $("session-ai").value) || options.ais[0];

  function fillModels() {
    const row = chosen();
    $("session-model").replaceChildren(option("", "CLI 기본값"), ...row.models.map((name) => option(name, name)));
    $("session-model").value = row.model || "";
    $("session-effort").replaceChildren(option("", "CLI 기본값"), ...row.efforts.map((name) => option(name, name)));
    $("session-effort").value = row.effort || "";
  }

  function drop() {
    plan = null;
    $("session-plan").hidden = true;
    $("session-facts").replaceChildren();
    $("session-handoff").textContent = "";
  }

  // What the chosen purpose is and which skills it brings, for the purposes that need explaining.
  function explain() {
    const about = options && options.about && options.about[$("session-purpose").value];
    $("session-explain").hidden = !about;
    $("session-explain-text").textContent = about ? about.text : "";
    $("session-skills").replaceChildren(...(about ? about.skills : []).map((skill) =>
      item("li", "", skill.name + ": " + skill.does + ". 쓰는 때: " + skill.when + ".")));
  }

  function fillPurposes(selected) {
    const names = Object.keys(options.purposes).filter((name) => (task ? !WITHOUT_TASK.includes(name) : WITHOUT_TASK.includes(name)));
    $("session-purpose").replaceChildren(...names.map((name) => option(name, options.purposes[name])));
    $("session-purpose").value = selected && names.includes(selected) ? selected : names[0];
    explain();
    $("session-detach").hidden = !task;
    $("session-about").textContent = task ? "작업 " + task.name + "에 대한 세션입니다. 세션을 열어도 작업 상태와 보고함은 그대로입니다."
      : lounge.current().name + " 폴더에서 새 대화를 엽니다.";
  }

  async function load() {
    drop();
    const project = lounge.current();
    options = null;
    explain();
    $("session-preview").disabled = true;
    if (!project) { $("session-about").textContent = "먼저 홈에서 프로젝트를 고르세요."; return; }
    if (task && task.project !== project.project_id) task = null;
    const data = await lounge.api("GET", base(project) + "/session-options");
    if (!data || lounge.stopped() || project !== lounge.current()) return;
    options = data;
    const before = $("session-ai").value;
    $("session-ai").replaceChildren(...data.ais.map((row) => option(row.ai, row.title)));
    if (data.ais.some((row) => row.ai === before)) $("session-ai").value = before; else $("session-ai").value = data.ais[0].ai;
    fillModels();
    fillPurposes(wanted);
    $("session-preview").disabled = false;
  }

  let wanted = null;

  function openFor(entry, purpose) {
    task = { name: entry.task, project: lounge.current().project_id };
    wanted = purpose;
    $("session-memo").value = "";
    return lounge.show("session");
  }

  async function preview() {
    drop();
    const project = lounge.current();
    if (!options || !project) return;
    const body = { ai: $("session-ai").value, purpose: $("session-purpose").value, model: $("session-model").value,
      effort: $("session-effort").value, memo: $("session-memo").value, ...(task ? { task: task.name } : {}) };
    const result = await call("POST", base(project) + "/session-preview", body);
    if (lounge.stopped() || project !== lounge.current()) return;
    if (!result.ok) { if (result.code !== "network") say(reason(result.code)); return; }
    say("");
    const shown = result.data.plan;
    plan = { project, body: { ...body, revision: result.data.revision, confirmation: result.data.confirmation } };
    $("session-facts").replaceChildren(...[
      "AI: " + shown.title + (shown.model ? ", 모델 " + shown.model : ", 모델은 CLI 기본값") + (shown.effort ? ", 사고 수준 " + shown.effort : ""),
      "여는 폴더: " + shown.folder,
      "실행할 명령: " + shown.command.join(" "),
      shown.handoff_file ? "먼저 읽을 인계 파일: " + shown.handoff_file : "인계 파일 없이 빈 대화로 시작합니다.",
      "열기 직전에 구독 로그인과 과금 설정을 다시 확인합니다. 그 뒤의 사용량은 구독 한도에서 나갑니다.",
    ].map((text) => item("li", "", text)));
    $("session-handoff").hidden = !shown.handoff;
    $("session-handoff").textContent = shown.handoff || "";
    $("session-plan").hidden = false;
  }

  async function open() {
    const target = plan;
    if (!target) return;
    plan = null;
    $("session-open").disabled = true;
    say("구독 로그인을 확인하는 중입니다…");
    const result = await call("POST", base(target.project) + "/session", target.body);
    $("session-open").disabled = false;
    if (lounge.stopped()) return;
    drop();
    if (result.ok) { say("새 창에서 열었습니다. 대화는 그 창에서 이어 가세요."); return; }
    const settings = (result.data && result.data.settings) || [];
    if (result.code !== "network") say(reason(result.code) + (settings.length ? " 설정 이름: " + settings.join(", ") : ""));
  }

  lounge.opened.session = load;
  $("menu-session").addEventListener("click", () => { wanted = null; });
  $("session-ai").addEventListener("change", () => { drop(); fillModels(); });
  for (const id of ["session-purpose", "session-model", "session-effort"]) $(id).addEventListener("change", drop);
  $("session-purpose").addEventListener("change", explain);
  $("session-memo").addEventListener("input", drop);
  $("session-preview").addEventListener("click", preview);
  $("session-open").addEventListener("click", open);
  $("session-cancel").addEventListener("click", drop);
  $("session-detach").addEventListener("click", () => { task = null; wanted = null; return load(); });
  // In the report box: open a session about this Task.
  lounge.extras.push((project, entry, row) => (entry.task ? [
    ...(row && row.running ? [] : [button("이어서 작업", () => openFor(entry, "continue"))]),
    button("원인 조사", () => openFor(entry, "investigate")),
    button("내 결정 전달", () => openFor(entry, "decide")),
  ] : []));
  lounge.onStop(() => { options = null; task = null; drop(); explain(); $("session-memo").value = ""; $("session-about").textContent = ""; });
})();
