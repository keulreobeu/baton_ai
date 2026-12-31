"use strict";
// BATON lounge page. The launch token is removed from the address before it is exchanged;
// the proof is kept only in this origin's sessionStorage and sent as X-Baton-Proof.
// When the session ends or any protected call returns 401, every protected value on the page
// is removed and no further protected request is made; only the reopen guidance remains.
(function () {
  const PROOF_KEY = "baton.lounge.proof";
  const MESSAGES = {
    folder_window_open: "폴더 선택 창이 이미 열려 있습니다. 작업 표시줄을 확인하세요.",
    path_invalid: "경로를 확인하세요. 전체 경로를 입력해야 합니다.",
    path_not_found: "폴더가 없습니다.",
    path_not_directory: "폴더가 아닙니다.",
    path_is_link: "링크 폴더(또는 링크 폴더 아래)는 따라가지 않습니다. 실제 폴더를 고르세요.",
    path_unreadable: "폴더를 읽을 수 없습니다.",
    not_git_worktree: "Git 작업 폴더가 아닙니다. 기존 Git 저장소만 연결할 수 있습니다.",
    git_unavailable: "Git을 실행할 수 없습니다.",
    path_in_use: "다른 활성 프로젝트가 쓰는 경로입니다.",
    identity_mismatch: "다른 저장소로 보입니다. 아래에서 다시 연결을 확인하거나 취소하세요.",
    project_not_active: "다시 연결해야 하는 프로젝트입니다. 기록만 볼 수 있습니다.",
    project_active: "사용 중인 프로젝트는 보관할 수 없습니다.",
    project_not_found: "프로젝트를 찾을 수 없습니다.",
    lounge_stopping: "라운지가 종료하는 중입니다.",
    revision_conflict: "다른 곳에서 파일이 바뀌어 저장하지 않았습니다. 아래 차이를 확인하고 다시 읽으세요.",
    policy_source_changed: "정책 정본 위치가 바뀌어 저장하지 않았습니다. 다시 읽으세요.",
    policy_invalid: "지원하지 않는 정책 값입니다.",
    routing_invalid: "지원하지 않는 라우팅 값입니다.",
    routing_edit_invalid: "이 라우팅 문서는 자동으로 고칠 수 없습니다. 문서를 직접 확인하세요.",
    routing_edit_unsupported: "이 라우팅 문서는 자동으로 고칠 수 없습니다. 문서를 직접 확인하세요.",
    path_is_link: "링크 폴더(또는 링크 폴더 아래)는 따라가지 않습니다. 실제 폴더를 고르세요.",
    install_plan_changed: "미리보기 뒤 설치 대상이 바뀌어 설치하지 않았습니다. 다시 미리보기 하세요.",
    operation_in_progress: "같은 승인으로 이미 처리 중입니다.",
    confirmation_required: "승인이 만료됐거나 이미 사용됐습니다. 다시 미리보기 하세요.",
    provider_refresh_in_progress: "이미 확인 중입니다.",
    provider_not_logged_in: "선택한 AI의 구독 로그인을 먼저 확인하세요.",
    ai_request_changed: "미리보기 뒤 요청 내용이나 대상 문서가 바뀌었습니다. 다시 미리보기 하세요.",
    ai_request_busy: "이 프로젝트에서 같은 목적의 AI 요청이 이미 진행 중입니다.",
    ai_delivery_not_configured: "이 라운지에는 AI 요청 전달이 구성되어 있지 않습니다.",
    policy_source_missing: "정책 정본이 없어 AI에 요청할 대상이 없습니다. 아래 안내대로 정본을 정하세요.",
    policy_source_ambiguous: "정책 정본 후보가 여럿입니다. 아래에서 하나를 지정한 뒤 다시 요청하세요.",
    policy_source_unsupported: "정책 문서의 값을 읽을 수 없어 요청하지 않습니다. 아래 안내를 보세요.",
    policy_source_invalid: "정책 정본을 읽을 수 없어 요청하지 않습니다.",
    policy_source_read_only: "정책 값이 프로젝트 지침 파일에 있어 라운지가 고치지 않습니다. 별도 정책 문서를 지정하세요.",
    policy_path_invalid: "프로젝트 안의 .md 파일 상대 경로를 입력하세요.",
    policy_source_instruction_file: "AGENTS.md·CLAUDE.md 같은 지침 파일은 정본으로 지정하지 않습니다.",
    policy_file_missing: "그 경로에 파일이 없습니다.",
    policy_source_protected: "Task 문서와 Task 이력 문서는 정책 정본으로 쓰거나 고치지 않습니다. 별도 정책 문서를 지정하세요.",
    policy_value_not_editable: "그 정책 줄은 문장이라 라운지가 고치지 않습니다. 문서에서 직접 한 값으로 적으세요.",
    host_isolation_unsupported: "이 AI는 모델의 파일 읽기를 막는 설정을 확인하지 못해 라운지에서 요청하지 않습니다.",
    policy_file_too_large: "파일이 너무 커서 정본으로 쓸 수 없습니다.",
    path_outside_project: "프로젝트 밖의 경로는 지정할 수 없습니다.",
    operation_not_found: "요청 기록을 찾을 수 없습니다(라운지가 다시 시작되었을 수 있습니다).",
  };
  const PROVIDER_STATES = {
    logged_in: "구독 로그인됨", logged_out: "로그인 필요", not_installed: "설치 안 됨", unknown: "확인 불가",
  };
  const PROVIDER_REASONS = {
    subscription: "공식 구독 로그인", cached_login: "저장된 로그인 있음(요금제는 CLI가 알려 주지 않음)", not_logged_in: "로그인되어 있지 않음",
    auth_not_confirmed: "구독 인증 방식을 확인하지 못함",
    non_subscription_auth: "구독이 아닌 인증(API 키 등)은 라운지가 쓰지 않음", unrecognized_output: "출력을 해석할 수 없음",
    timeout: "시간 초과", command_failed: "명령 실행 실패", executable_not_found: "CLI를 찾지 못함",
    not_observed: "아직 확인하지 않음",
  };
  const INSTALL_STATES = {
    install: "새로 설치", unchanged: "이미 같은 버전 설치됨(변경 없음)", conflict: "사용자 수정본 있음(보존, 설치 안 함)",
    busy: "다른 설치가 진행 중", blocked: "링크 경로라 설치할 수 없음", source_unavailable: "설치 원본을 확인할 수 없음",
    installer_unavailable: "신뢰된 설치기를 찾지 못함",
  };
  const OUTCOMES = {
    installed: "설치 완료", unchanged: "변경 없음", conflict: "충돌 — 기존 파일 보존", failed: "실패",
    busy: "다른 설치가 진행 중", blocked: "설치할 수 없음", source_unavailable: "설치 원본 확인 불가",
    installer_unavailable: "설치기 없음", applied: "AI 제안을 검사해 적용함",
  };
  const AI_ERRORS = {
    cli_not_found: "CLI를 찾지 못함", cli_failed: "CLI 실행 실패", cli_reported_error: "CLI가 오류를 보고함",
    cli_stopped: "실행이 중단됨", timeout: "시간 초과", reply_unrecognized: "답을 해석할 수 없음",
    proposal_invalid: "허용 범위 밖의 제안이라 적용하지 않음", revision_conflict: "요청 뒤 문서가 바뀌어 적용하지 않음",
    policy_source_changed: "요청 뒤 정본 위치가 바뀌어 적용하지 않음", internal_error: "내부 오류",
    host_isolation_unsupported: "이 AI는 모델의 파일 읽기를 막는 설정을 확인하지 못해 요청하지 않음",
    billing_blocked: "구독이 아닌 과금 경로 설정이 있어 보내지 않음", auth_not_confirmed: "보내기 직전 구독 로그인을 확인하지 못해 보내지 않음",
    cli_controls_unsupported: "설치된 CLI가 필요한 제한 옵션을 지원하지 않아 보내지 않음",
    cli_controls_unknown: "CLI 도움말을 확인하지 못해 보내지 않음", cli_version_unknown: "CLI 버전을 확인하지 못해 보내지 않음",
    cli_check_failed: "보내기 전 확인을 실행하지 못해 보내지 않음",
    host_changed: "승인 뒤 CLI 실행 파일·버전·설정이 바뀌어 보내지 않음",
    policy_value_not_editable: "문장으로 적힌 정책 줄이라 적용하지 않음",
    policy_source_protected: "Task 문서라 적용하지 않음",
  };
  const PURPOSES = { policy: "운영 정책 정리", routing: "모델 라우팅 정리" };
  const AI_POLL_MS = 1000;
  const HOSTS = { codex: "Codex", claude: "Claude" };
  const STATE_LABELS = {
    active: "사용 중",
    reconnect_required: "다시 연결 필요",
    identity_unknown: "식별 확인 필요",
    archived: "보관됨",
  };
  const PROTECTED_TEXT = ["current-name", "current-path", "browse-path", "message", "detail-title", "detail-meta",
    "detail-settings", "reconnect-confirm-text", "setup-title", "setup-meta", "policy-source", "routing-source",
    "routing-next", "routing-preview-result", "register-result", "conflict-text", "ai-preview-text", "ai-result"];
  const PROTECTED_LISTS = ["projects", "browse-list", "detail-requests", "providers", "policy-fields", "routing-roles",
    "routing-provider", "routing-preset", "preview-author", "conflict-list", "install-plans", "ai-host", "ai-purpose",
    "policy-candidates"];
  const PROTECTED_INPUTS = ["register-path", "default-folder", "preview-approved", "policy-path"];
  const PROTECTED_PANELS = ["setup", "install", "ai-request", "conflict", "ai-panel", "policy-designate"];
  const $ = (id) => document.getElementById(id);
  let stopped = false;
  let pendingReconnect = null;
  let detailProject = null;
  let setupProject = null;
  let setupView = null;
  let aiPreview = null;
  let aiOperation = null;
  const stopHooks = [];
  const projectHooks = [];

  function proof() {
    try { return sessionStorage.getItem(PROOF_KEY); } catch (e) { return null; }
  }

  function showReopen() {
    stopped = true;
    pendingReconnect = null;
    detailProject = null;
    try { sessionStorage.removeItem(PROOF_KEY); } catch (e) { /* ignore */ }
    for (const id of PROTECTED_TEXT) $(id).textContent = "";
    for (const id of PROTECTED_LISTS) $(id).replaceChildren();
    for (const id of PROTECTED_INPUTS) $(id).value = "";
    for (const id of PROTECTED_PANELS) $(id).hidden = true;
    setupProject = null;
    setupView = null;
    aiPreview = null;
    aiOperation = null;
    $("current").hidden = true;
    $("app").hidden = true;
    $("detail").hidden = true;
    $("reconnect-confirm").hidden = true;
    $("end-session").hidden = true;
    $("stop-lounge").hidden = true;
    $("reopen").hidden = false;
    for (const hook of stopHooks) hook();
  }

  function say(text) { if (!stopped) $("message").textContent = text || ""; }

  // Returns { ok, data, code }. A 401 ends the page state; nothing else is fetched afterwards.
  async function call(method, path, body) {
    if (stopped) return { ok: false, code: "stopped" };
    const value = proof();
    if (!value) { showReopen(); return { ok: false, code: "stopped" }; }
    const headers = { "X-Baton-Proof": value };
    const options = { method, headers, credentials: "same-origin", cache: "no-store" };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    let response;
    try { response = await fetch(path, options); } catch (e) {
      say("라운지와 연결할 수 없습니다.");
      return { ok: false, code: "network" };
    }
    if (stopped) return { ok: false, code: "stopped" };
    if (response.status === 401 || (response.ok && (path === "/api/session/end" || path === "/api/lounge/stop"))) {
      showReopen();
      return { ok: false, code: "stopped" };
    }
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (stopped) return { ok: false, code: "stopped" };
    if (!response.ok) return { ok: false, code: (data && data.error) || "failed", data };
    return { ok: true, data };
  }

  async function api(method, path, body) {
    const result = await call(method, path, body);
    if (stopped) return null;
    if (result.ok) return result.data;
    if (result.code !== "stopped" && result.code !== "network") say(MESSAGES[result.code] || "요청을 처리하지 못했습니다.");
    return null;
  }

  async function exchange(token) {
    let response;
    try {
      response = await fetch("/api/session", {
        method: "POST", credentials: "same-origin", cache: "no-store",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }),
      });
    } catch (e) { return false; }
    if (!response.ok) return false;
    let data = null;
    try { data = await response.json(); } catch (e) { return false; }
    if (!data || typeof data.proof !== "string") return false;
    try { sessionStorage.setItem(PROOF_KEY, data.proof); } catch (e) { return false; }
    return true;
  }

  function item(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(label, handler, className) {
    const node = item("button", className || "", label);
    node.type = "button";
    node.addEventListener("click", handler);
    return node;
  }

  function shortId(projectId) { return "ID " + String(projectId).slice(0, 8); }

  function renderCurrent(projects, settings) {
    const selected = projects.find((p) => p.project_id === settings.last_selected && p.state === "active");
    $("current").hidden = false;
    $("current-name").textContent = selected ? selected.name : "선택한 프로젝트 없음";
    $("current-path").textContent = selected ? selected.path : "";
  }

  function render(data) {
    if (stopped) return;
    cancelReconnect();
    const list = $("projects");
    list.replaceChildren();
    $("empty").hidden = data.projects.length !== 0;
    const total = data.projects.filter((p) => p.state !== "archived").length;
    $("projects-title").textContent = "등록한 프로젝트" + (total ? " " + total + "개" : "");
    for (const project of data.projects) {
      const row = item("li");
      row.dataset.projectId = project.project_id;
      row.dataset.state = project.state;
      row.append(item("span", "name", project.name), item("span", "path", project.path),
        item("span", "project-id", shortId(project.project_id)),
        item("span", "state " + project.state, STATE_LABELS[project.state] || project.state));
      if (project.state === "active") {
        row.append(button("선택", () => select(project.project_id)));
      }
      row.append(button("기록 보기", () => { cancelReconnect(); return showDetail(project.project_id); }));
      if (project.state === "reconnect_required" || project.state === "identity_unknown") {
        row.append(button("다시 연결", () => beginReconnect(project)),
          button("보관", () => archiveProject(project.project_id)));
      }
      list.append(row);
    }
    if (data.settings.default_folder && !$("default-folder").value) $("default-folder").value = data.settings.default_folder;
    renderCurrent(data.projects, data.settings);
    for (const hook of projectHooks) hook(data);
  }

  async function refresh() {
    const data = await api("GET", "/api/projects");
    if (data) render(data);
    if (data && detailProject) await showDetail(detailProject);
    if (data) {
      const selected = data.projects.find((p) => p.project_id === data.settings.last_selected && p.state === "active");
      if (selected) await loadSetup(selected.project_id); else hideSetup();
    }
  }

  // --- AC-05 AI connection: both hosts side by side, each refreshed on its own --------------
  function when(seconds) {
    if (typeof seconds !== "number") return "아직 확인하지 않음";
    try { return new Date(seconds * 1000).toLocaleString("ko-KR"); } catch (e) { return String(seconds); }
  }

  function providerCard(value) {
    const card = item("div", "host");
    card.dataset.provider = value.provider;
    const state = value.state ? (PROVIDER_STATES[value.state] || "확인 불가") : "아직 확인 안 함";
    card.append(item("div", "title", value.label),
      item("div", "state " + (value.state || "unknown"), state),
      item("div", "muted", PROVIDER_REASONS[value.reason] || ""),
      item("div", "muted", "근거 명령: " + value.command + " · 마지막 확인: " + when(value.observed_at)),
      item("div", "muted", "CLI 버전: " + (value.version || "알 수 없음") + (value.verified_version ? " (검증 버전 " + value.verified_version + ")" : "")
        + (value.version && value.verified_version && !value.version_matches ? " — 검증 버전과 다름" : "")),
      item("div", "muted", "실행 파일: " + (value.executable || "알 수 없음") + (value.provider === "antigravity" ? "" : " (AI 요청도 이 파일을 실행)")),
      item("div", "muted", "모델: CLI 기본 설정. 프로젝트별 작성·검토 모델은 프로젝트 설정의 라우팅에서 정합니다."));
    card.append(button("다시 확인", () => refreshProvider(value.provider)));
    return card;
  }

  function renderProviders(items) {
    const list = $("providers");
    list.replaceChildren(...items.map(providerCard));
    $("ai-panel").hidden = false;
  }

  async function loadProviders() {
    const data = await api("GET", "/api/providers");
    if (data && !stopped) renderProviders(data.providers);
  }

  async function refreshProvider(provider) {
    const result = await call("POST", "/api/providers/" + encodeURIComponent(provider) + "/refresh", {});
    if (stopped) return;
    if (!result.ok) { if (result.code !== "network") say(MESSAGES[result.code] || "상태를 확인하지 못했습니다."); return; }
    // Only this host's card changes; the other host keeps its own observation.
    const cards = Array.from($("providers").children);
    const index = cards.findIndex((c) => c.dataset.provider === provider);
    if (index >= 0) { cards[index] = providerCard(result.data); $("providers").replaceChildren(...cards); }
    else await loadProviders();
  }

  // --- AC-06 project settings ----------------------------------------------------------------
  function hideSetup() {
    setupProject = null;
    setupView = null;
    aiPreview = null;
    aiOperation = null;
    for (const id of ["setup", "install", "ai-request", "conflict", "policy-designate"]) $(id).hidden = true;
    for (const id of ["policy-fields", "routing-roles", "install-plans", "conflict-list", "policy-candidates"]) $(id).replaceChildren();
  }

  function option(value, label, selected) {
    const node = item("option", "", label);
    node.value = value;
    if (selected) node.selected = true;
    return node;
  }

  function fillSelect(id, entries, current) {
    const select = $(id);
    select.replaceChildren(...entries.map(([value, label]) => option(value, label, value === current)));
    select.value = current;
  }

  // SETUP section 5 source: one existing project Markdown (linked from the instructions,
  // .baton/project.md, a baton-policy block) or one path the user designated here.
  const POLICY_ORIGINS = { instructions: "프로젝트 지침 파일", conventional: ".baton/project.md", block: "baton-policy 블록",
    designated: "라운지에서 지정" };
  function originText(origins) {
    return (origins || []).map((o) => o.startsWith("pointed:") ? o.slice(8) + "가 가리키는 문서" : (POLICY_ORIGINS[o] || o)).join(", ");
  }

  function renderDesignation(policy, show) {
    $("policy-designate").hidden = !show;
    $("policy-designate-clear").hidden = !policy.designated;
    if (show && policy.designated && !$("policy-path").value) $("policy-path").value = policy.designated;
  }

  function renderPolicy(policy) {
    const fields = $("policy-fields");
    fields.replaceChildren();
    $("policy-candidates").replaceChildren();
    $("policy-save").hidden = !(policy.state === "identified" && policy.writable);
    const designated = policy.designated ? " (라운지에서 지정한 정본: " + policy.designated + ")" : "";
    if (policy.state === "missing") {
      $("policy-source").textContent = (policy.designated
        ? "지정한 정책 문서가 없습니다(" + policy.designated + "). 파일을 되돌리거나 지정을 바꾸세요."
        : "정책 정본 없음 — 프로젝트 지침이 가리키는 문서, .baton/project.md, baton-policy 블록에서 다섯 정책 값을 찾지 못했습니다.")
        + " SETUP의 B절대로 프로젝트의 정책 문서 한 곳에 값을 적고 지침에서 연결하거나, 이미 있는 문서를 아래에서 지정하세요.";
      renderDesignation(policy, true);
      return;
    }
    if (policy.state === "ambiguous") {
      $("policy-source").textContent = (policy.error === "policy_duplicate_key"
        ? "정책 문서 " + policy.path + "에 같은 정책이 두 번 있습니다. 한 곳만 남기세요."
        : "정책 값을 가진 문서가 여럿입니다(" + policy.candidate_count + "곳). 라운지는 하나를 추측하지 않습니다. 정본으로 쓸 문서 하나를 고르세요.")
        + designated + " 저장하지 않습니다.";
      for (const path of policy.candidates || []) {
        const row = item("li", "", path);
        if (policy.error !== "policy_duplicate_key") row.append(button("이 문서를 정본으로 지정", () => designatePolicy(path)));
        $("policy-candidates").append(row);
      }
      renderDesignation(policy, Boolean(policy.designated));
      return;
    }
    if (policy.state === "unsupported") {
      $("policy-source").textContent = "정책 문서를 찾았지만 다섯 값을 읽을 수 없습니다(" + (policy.candidates || []).join(", ")
        + "). 자유 서술은 그대로 두고, 그 문서에 '- Roadmap: Auto'처럼 한 줄에 한 값(또는 '| Roadmap | Auto |' 표 행)을 적으면 라운지가 읽습니다."
        + designated + " 저장하지 않습니다.";
      renderDesignation(policy, true);
      return;
    }
    if (policy.state !== "identified") {
      $("policy-source").textContent = (policy.error === "policy_source_protected"
        ? "지정한 문서(" + policy.path + ")는 Task 문서라 정책 정본으로 쓰지 않습니다. 다른 문서를 지정하세요."
        : "정책 정본을 읽을 수 없습니다(" + (policy.error || policy.state) + ").") + designated;
      renderDesignation(policy, true);
      return;
    }
    $("policy-source").textContent = "출처: " + policy.path + " · " + originText(policy.origins)
      + (policy.writable ? "" : " — 프로젝트 지침 파일이라 라운지가 고치지 않습니다(읽기 전용).")
      + ((policy.protected || []).length ? " · Task 문서는 정본 후보에서 뺐습니다: " + policy.protected.join(", ") : "");
    renderDesignation(policy, Boolean(policy.designated));
    for (const key of Object.keys(policy.allowed)) {
      const current = policy.values[key];
      const select = item("select");
      select.dataset.key = key;
      const entries = policy.allowed[key].map((v) => [v, v]);
      if (current.value === null) entries.unshift(["", "(미설정)"]);
      else if (!current.recognized) entries.unshift([current.value, current.value + " (인식 못함, 그대로 둠)"]);
      select.replaceChildren(...entries.map(([v, l]) => option(v, l, v === (current.value || ""))));
      select.value = current.value || "";
      if (current.editable === false) select.disabled = true;  // a sentence, never rewritten
      fields.append(item("label", "", key), select);
    }
  }

  async function designatePolicy(path) {
    if (!setupProject) return;
    const value = path === undefined ? $("policy-path").value.trim() : path;
    const result = await call("POST", "/api/projects/" + encodeURIComponent(setupProject) + "/policy-source",
      { path: value === "" ? null : value });
    if (stopped) return;
    if (!result.ok) { if (result.code !== "network") say(MESSAGES[result.code] || "정본을 지정하지 못했습니다."); return; }
    if (setupView) setupView.policy = result.data.policy;
    renderPolicy(result.data.policy);
    say(value ? "정책 정본을 지정하고 다시 읽었습니다. 프로젝트 파일은 바꾸지 않았습니다." : "정본 지정을 해제했습니다.");
  }

  function renderRouting(view) {
    $("routing-roles").replaceChildren();
    $("routing-save").hidden = view.state !== "ok";
    if (view.state !== "ok") {
      $("routing-source").textContent = "라우팅 문서를 읽을 수 없습니다(" + (view.error || view.state) + "). 저장하지 않습니다.";
      fillSelect("routing-provider", [], "");
      fillSelect("routing-preset", [], "");
      return;
    }
    $("routing-source").textContent = view.source === "project" ? "출처: " + view.path
      : view.source === "project_reference"
        ? "출처: 프로젝트의 " + view.path + "(baton-routing.md 없음). 저장하면 그 내용을 복사해 프로젝트 루트에 baton-routing.md를 만듭니다."
        : "출처: 기본 제공 문서(프로젝트의 baton-routing.md 없음). 저장하면 프로젝트 루트에 baton-routing.md를 만듭니다.";
    fillSelect("routing-provider", view.providers.map((v) => [v, HOSTS[v] || v]), view.active.provider);
    fillSelect("routing-preset", view.presets.map((v) => [v, v]), view.active.preset);
    for (const role of view.roles) {
      $("routing-roles").append(item("li", "", role.role + " · " + role.label + " · " + role.choice + " (" + role.source + ")"));
    }
    fillSelect("preview-author", view.roles.map((r) => [r.role, r.role + " — " + r.label]), "implement-local");
  }

  function renderInstallStates(installs) {
    const list = $("install-plans");
    list.replaceChildren();
    for (const plan of installs) list.append(installCard(plan, null));
  }

  function installCard(plan, onApprove) {
    const card = item("div", "host");
    card.dataset.host = plan.host;
    card.append(item("div", "title", plan.label + " · " + plan.target),
      item("div", "muted", "대상 프로젝트 루트: " + plan.destination),
      item("div", "state", INSTALL_STATES[plan.state] || plan.state));
    if (plan.error) card.append(item("div", "readonly", "코드: " + plan.error));
    if (onApprove) {
      card.append(item("div", "muted", "실행할 명령: " + plan.command));
      const files = item("ul", "files");
      for (const name of plan.files.slice(0, 12)) files.append(item("li", "", name));
      if (plan.files.length > 12) files.append(item("li", "", "외 " + (plan.files.length - 12) + "개"));
      card.append(item("div", "muted", "변경: " + plan.target + " 폴더와 파일 " + plan.file_count + "개 생성"), files);
      const approve = button("승인하고 설치 (" + plan.label + ")", onApprove);
      approve.dataset.approve = "1";
      card.append(approve);
    }
    return card;
  }

  async function loadSetup(projectId, options) {
    const data = await api("GET", "/api/projects/" + encodeURIComponent(projectId) + "/setup");
    if (!data || stopped) return;
    if (setupProject !== projectId && !(options && options.keepAi)) {
      aiOperation = null;
      $("ai-preview-text").textContent = "";
      $("ai-result").textContent = "";
      $("ai-approve").hidden = true;
      $("policy-path").value = "";
    }
    setupProject = projectId;
    setupView = data;
    $("setup").hidden = false;
    $("install").hidden = false;
    $("ai-request").hidden = false;
    $("conflict").hidden = true;
    $("setup-title").textContent = data.project.name + " 설정";
    $("setup-meta").textContent = data.project.path + " · " + shortId(data.project.project_id);
    renderPolicy(data.policy);
    renderRouting(data.routing);
    renderInstallStates(data.installs);
    fillSelect("ai-host", Object.entries(HOSTS), $("ai-host").value || "codex");
    fillSelect("ai-purpose", Object.entries(PURPOSES), $("ai-purpose").value || "policy");
    if (data.providers) renderProviders(data.providers);
  }

  function showConflict(code, differences, noDetails) {
    $("conflict").hidden = false;
    $("conflict-text").textContent = MESSAGES[code] || "저장하지 않았습니다.";
    const list = $("conflict-list");
    list.replaceChildren();
    if (!differences?.length && noDetails) list.append(item("li", "", noDetails));
    for (const d of differences || []) {
      list.append(item("li", "", d.field + ": 읽은 값 " + (d.read === null ? "(없음)" : d.read) + " → 현재 "
        + (d.current === null ? "(없음)" : d.current)));
    }
    const again = item("li");
    again.append(button("다시 읽기", () => loadSetup(setupProject)));
    list.append(again);
  }

  async function savePolicy() {
    if (!setupView || setupView.policy.state !== "identified") return;
    const policy = setupView.policy;
    const values = {};
    for (const node of $("policy-fields").children) {
      if (!node.dataset || !node.dataset.key) continue;
      const key = node.dataset.key;
      if (node.value && node.value !== (policy.values[key].value || "") && policy.allowed[key].includes(node.value)) {
        values[key] = node.value;
      }
    }
    if (Object.keys(values).length === 0) { say("바뀐 정책 값이 없습니다."); return; }
    const base = "/api/projects/" + encodeURIComponent(setupProject);
    const result = await call("POST", base + "/policy",
      { path: policy.path, revision: policy.revision, values, base_values: policy.values });
    if (stopped) return;
    if (!result.ok) {
      if (result.code === "revision_conflict" || result.code === "policy_source_changed") {
        showConflict(result.code, result.data && result.data.differences);
      }
      if (result.code !== "network") say(MESSAGES[result.code] || "저장하지 못했습니다.");
      return;
    }
    setupView.policy = result.data.policy;
    renderPolicy(result.data.policy);
    say(result.data.status === "saved" ? "정책을 저장하고 다시 읽었습니다." : "저장 뒤 다시 읽은 내용이 다릅니다. 확인하세요.");
  }

  async function saveRouting() {
    if (!setupView || setupView.routing.state !== "ok") return;
    const view = setupView.routing;
    const body = { revision: view.revision, provider: $("routing-provider").value, preset: $("routing-preset").value,
      base_active: view.active, profile_sha256: view.profile_sha256 };
    const result = await call("POST", "/api/projects/" + encodeURIComponent(setupProject) + "/routing", body);
    if (stopped) return;
    if (!result.ok) {
      if (result.code === "revision_conflict") {
        const differences = [...(result.data?.differences || [])];
        const choices = result.data?.current?.role_choices;
        for (const row of view.roles) {
          const current = choices?.[row.role];
          if (typeof row.choice === "string" && typeof current === "string" && row.choice !== current)
            differences.push({field: row.role, read: row.choice, current});
        }
        showConflict(result.code, differences, "라우팅 문서의 리비전이 바뀌었습니다. 다시 읽어 현재 설정을 확인하세요.");
      }
      if (result.code !== "network") say(MESSAGES[result.code] || "저장하지 못했습니다.");
      return;
    }
    setupView.routing = result.data.routing;
    renderRouting(result.data.routing);
    const next = result.data.next_task;
    $("routing-next").textContent = "다음 신규 Task 기본값: " + next.provider + " · " + next.preset + " (프로필 "
      + String(next.profile_sha256).slice(0, 12) + ")";
    say(result.data.status === "unchanged" ? "바뀐 라우팅 값이 없습니다." : "라우팅을 저장하고 다시 읽었습니다.");
  }

  function describeSelection(label, selection) {
    if (!selection) return label + ": 없음";
    const chosen = selection.supported ? selection.supported.provider + " " + selection.supported.model + " "
      + selection.supported.effort : "대기(" + (selection.blocker || "지원 없음") + ")";
    return label + " " + selection.role + ": " + chosen;
  }

  async function previewRouting() {
    if (!setupProject) return;
    const approved = $("preview-approved").value.split("\n").map((v) => v.trim()).filter((v) => v);
    const body = { provider: $("routing-provider").value || undefined, preset: $("routing-preset").value || undefined,
      author: $("preview-author").value, approved };
    const data = await api("POST", "/api/projects/" + encodeURIComponent(setupProject) + "/routing-preview", body);
    if (!data || stopped) return;
    const resolved = data.resolve;
    $("routing-preview-result").textContent = !resolved ? "" : resolved.error ? "미리보기 대기: " + resolved.error
      : [describeSelection("작성", resolved.author), describeSelection("검토", resolved.reviewer)].join("\n");
  }

  // --- AC-07 install: each selected host previewed and approved on its own -----------------
  async function previewHost(project, host) {
    const data = await api("POST", "/api/projects/" + encodeURIComponent(project) + "/install-preview", { host });
    if (stopped || project !== setupProject || !data) return null;
    const plan = data.plan;
    const card = installCard(plan, plan.confirmation ? () => approveInstall(project, plan, card) : null);
    return card;
  }

  async function previewInstall() {
    if (!setupProject) return;
    const hosts = ["codex", "claude"].filter((h) => $("install-" + h).checked);
    if (hosts.length === 0) { say("설치할 대상을 하나 이상 고르세요."); return; }
    const project = setupProject;
    const list = $("install-plans");
    list.replaceChildren();
    for (const host of hosts) {
      const card = await previewHost(project, host);
      if (stopped || project !== setupProject) return;
      if (card) list.append(card);
    }
  }

  // Retry re-previews only this card's host; the other host's card (pending or finished) stays.
  async function retryInstall(project, host, card) {
    const fresh = await previewHost(project, host);
    if (!fresh || stopped || project !== setupProject) return;
    const cards = Array.from($("install-plans").children);
    const index = cards.indexOf(card);
    if (index >= 0) { cards[index] = fresh; $("install-plans").replaceChildren(...cards); }
  }

  async function approveInstall(project, plan, card) {
    if (card.dataset.used) return;
    card.dataset.used = "1";
    // The approval button is removed at once: one approval, one submission.
    card.replaceChildren(...Array.from(card.children).filter((c) => !(c.dataset && c.dataset.approve)));
    card.append(item("div", "muted", "설치 중…"));
    const result = await call("POST", "/api/projects/" + encodeURIComponent(project) + "/install",
      { host: plan.host, revision: plan.revision, confirmation: plan.confirmation });
    if (stopped) return;
    card.replaceChildren(item("div", "title", plan.label + " · " + plan.target));
    if (result.ok) {
      const outcome = result.data.outcome;
      card.append(item("div", "outcome " + outcome, OUTCOMES[outcome] || outcome));
      if (result.data.error) card.append(item("div", "readonly", "코드: " + result.data.error));
      card.append(item("div", "muted", "다시 읽은 상태: " + (INSTALL_STATES[result.data.readback.state] || result.data.readback.state)));
    } else {
      card.append(item("div", "outcome failed", MESSAGES[result.code] || "설치하지 못했습니다."));
    }
    if (!result.ok || result.data.outcome !== "installed") {
      card.append(button("다시 미리보기 (" + plan.label + ")", () => retryInstall(project, plan.host, card)));
    }
  }

  // --- AC-07 AI-assisted setup request ---------------------------------------------------
  function describeAi(request) {
    const p = request.permissions;
    return [
      "대상 프로젝트: " + request.destination,
      "목적: " + (PURPOSES[request.purpose] || request.purpose) + " · AI: " + (HOSTS[request.host] || request.host),
      "바꿀 수 있는 것: " + p.write_paths.join(", ") + "의 " + p.write_keys.join(", ")
        + " (revision " + String(p.bound_revision).slice(0, 12) + "에 묶음)",
      p.blocked ? "권한: 이 AI로는 요청하지 않음 — " + (AI_ERRORS[p.blocked] || p.blocked)
        : "권한: 모델 쓰기 없음 · 도구 없음 · MCP 없음 · 사용자 hook·plugin·skill 끔 · 사용자 설정 파일 무시"
          + (p.managed_policy === "applies_if_present" ? " · 관리자 정책과 관리 플러그인의 hook은 있으면 적용됨" : "")
          + " · 빈 임시 폴더에서 실행"
          + " · 모델이 읽는 것은 요청문뿐 · 과금·비밀 환경 변수 제거 · BATON이 검사 뒤 적용 · 네트워크 설치·인증 값·Git 없음"
          + " · 구독 로그인만 · 보내기 직전 과금·버전·제한 옵션·로그인 다시 확인 · 시간 상한 " + p.timeout_seconds + "초",
      "실행: " + (p.cli || "없음"),
      "보낼 요청:", request.prompt,
    ].join("\n");
  }

  async function previewAi() {
    if (!setupProject) return;
    aiPreview = null;
    $("ai-approve").hidden = true;
    $("ai-result").textContent = "";
    $("ai-preview-text").textContent = "";
    const body = { host: $("ai-host").value, purpose: $("ai-purpose").value };
    const result = await call("POST", "/api/projects/" + encodeURIComponent(setupProject) + "/ai-preview", body);
    if (stopped) return;
    if (!result.ok) {
      if (result.code !== "network") $("ai-result").textContent = MESSAGES[result.code] || "요청을 준비하지 못했습니다.";
      return;
    }
    const preview = result.data.preview;
    const check = preview.host_check || {};
    $("ai-preview-text").textContent = describeAi(preview.request)
      + (check.executable ? "\n실행 파일: " + check.executable + " · 버전 " + (check.version || "알 수 없음")
        + (check.version && !check.version_matches ? " (검증 버전 " + check.verified_version + "과 다름)" : "") : "");
    if (preview.confirmation) {
      aiPreview = { project: setupProject, ...body, revision: preview.revision, confirmation: preview.confirmation };
      $("ai-approve").hidden = false;
    } else if (check.error && AI_ERRORS[check.error]) {
      $("ai-result").textContent = "요청할 수 없습니다 — " + AI_ERRORS[check.error]
        + ((check.findings || []).length ? " (" + check.findings.join(", ") + ")" : "");
    } else {
      $("ai-result").textContent = "이 AI의 구독 로그인이 확인되지 않아 요청할 수 없습니다. AI 연결에서 다시 확인하세요.";
    }
  }

  function wait(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

  function showAiOutcome(data) {
    const outcome = data.outcome;
    const lines = [(OUTCOMES[outcome] || outcome) + (data.error ? " — " + (AI_ERRORS[data.error] || data.error) : "")
      + ((data.findings || []).length ? " (" + data.findings.join(", ") + ")" : "")];
    if (data.delivered === false) lines.push("AI에 요청을 보내지 않았습니다.");
    if (data.proposal && data.proposal.values) {
      const keys = Object.keys(data.proposal.values);
      lines.push(keys.length ? "제안: " + keys.map((k) => k + " → " + data.proposal.values[k]).join(", ") : "제안: 바꿀 값 없음");
    }
    if (data.proposal && data.proposal.active) lines.push("제안: " + data.proposal.active.provider + " · " + data.proposal.active.preset);
    lines.push("작업이 끝난 뒤 실제 상태를 다시 읽었습니다.");
    if (outcome !== "applied" && outcome !== "unchanged") lines.push("다시 하려면 요청 미리보기부터 다시 하세요.");
    $("ai-result").textContent = lines.join("\n");
  }

  async function followAi(project, operation) {
    aiOperation = operation;
    $("ai-result").textContent = "AI에 요청을 보냈습니다. 끝나면 결과와 실제 상태를 보입니다…";
    while (!stopped && aiOperation === operation) {
      await wait(AI_POLL_MS);
      if (stopped || aiOperation !== operation) return;
      const result = await call("GET", "/api/projects/" + encodeURIComponent(project) + "/operations/" + encodeURIComponent(operation));
      if (stopped || aiOperation !== operation) return;
      if (!result.ok) {
        if (result.code === "network") continue;
        $("ai-result").textContent = MESSAGES[result.code] || "요청 결과를 확인하지 못했습니다.";
        aiOperation = null;
        return;
      }
      if (result.data.state === "running") continue;
      aiOperation = null;
      if (result.data.status !== 200) { $("ai-result").textContent = MESSAGES[result.data.result.error] || "요청하지 못했습니다."; return; }
      showAiOutcome(result.data.result);
      // Project state is read again only now that the operation has finished.
      if (project === setupProject) await loadSetup(setupProject, { keepAi: true });
      return;
    }
  }

  async function approveAi() {
    const target = aiPreview;
    if (!target) return;
    aiPreview = null;
    $("ai-approve").hidden = true;
    const result = await call("POST", "/api/projects/" + encodeURIComponent(target.project) + "/ai-request",
      { host: target.host, purpose: target.purpose, revision: target.revision, confirmation: target.confirmation });
    if (stopped) return;
    if (!result.ok) {
      if (result.code === "operation_in_progress" && result.data && result.data.operation) {
        await followAi(target.project, result.data.operation);
        return;
      }
      $("ai-result").textContent = MESSAGES[result.code] || "요청하지 못했습니다.";
      return;
    }
    if (result.data.state === "running" && result.data.operation) { await followAi(target.project, result.data.operation); return; }
    if (result.data.outcome) showAiOutcome(result.data);
  }

  async function select(projectId) {
    cancelReconnect();
    if (await api("POST", "/api/select", { project_id: projectId })) {
      say("");
      await refresh();
      return true;
    }
    return false;
  }

  async function showDetail(projectId) {
    const base = "/api/projects/" + encodeURIComponent(projectId);
    const history = await api("GET", base + "/history");
    if (!history || stopped) return;
    const settings = await api("GET", base + "/settings");
    if (!settings || stopped) return;
    detailProject = projectId;
    const project = history.project;
    $("detail").hidden = false;
    $("detail-title").textContent = project.name + " 기록";
    $("detail-meta").textContent = project.path + " · " + shortId(project.project_id) + " · "
      + (STATE_LABELS[project.state] || project.state);
    $("detail-readonly").hidden = !history.read_only;
    $("detail-settings").textContent = JSON.stringify(settings.value, null, 2);
    const list = $("detail-requests");
    list.replaceChildren();
    $("detail-empty").hidden = history.requests.length !== 0;
    for (const request of history.requests) {
      const row = item("li");
      row.append(item("span", "", [request.task_id, request.kind, request.state].join(" · ")));
      if (request.last_observed) row.append(item("span", "muted", " · 마지막 관측 " + request.last_observed));
      if (request.notice) row.append(item("span", "readonly", " · " + request.notice));
      list.append(row);
    }
  }

  function closeDetail() {
    detailProject = null;
    $("detail").hidden = true;
    $("detail-requests").replaceChildren();
    $("detail-settings").textContent = "";
  }

  function cancelReconnect() {
    pendingReconnect = null;
    $("reconnect-confirm").hidden = true;
    $("reconnect-confirm-text").textContent = "";
  }

  function beginReconnect(project) {
    cancelReconnect();
    const path = $("register-path").value.trim();
    if (!path) { say("새 경로를 작업 폴더 경로에 입력한 뒤 다시 연결을 누르세요."); return; }
    pendingReconnect = { project, path };
    return reconnectProject(pendingReconnect, false);
  }

  async function reconnectProject(target, confirmed) {
    const { project, path } = target;
    if (stopped || target !== pendingReconnect || path !== $("register-path").value.trim()) {
      cancelReconnect();
      return;
    }
    $("reconnect-confirm").hidden = true;
    const body = confirmed ? { path, confirm: true } : { path };
    const result = await call("POST", "/api/projects/" + encodeURIComponent(project.project_id) + "/reconnect", body);
    if (stopped || target !== pendingReconnect) return;
    if (result.ok) {
      cancelReconnect();
      say(result.data.status === "identity_unknown" ? "식별 정보를 확인할 수 없어 읽기 전용입니다." : "다시 연결했습니다.");
      await refresh();
      return;
    }
    if (result.code === "stopped") return;
    if (result.code === "identity_mismatch" && !confirmed) {
      $("reconnect-confirm-text").textContent = project.name + " (ID " + project.project_id + ", " + project.path
        + ")을 다른 저장소 " + path + "에 다시 연결할까요?";
      $("reconnect-confirm").hidden = false;
    } else {
      cancelReconnect();
    }
    say(MESSAGES[result.code] || "요청을 처리하지 못했습니다.");
  }

  async function archiveProject(projectId) {
    cancelReconnect();
    if (await api("POST", "/api/projects/" + encodeURIComponent(projectId) + "/archive", {})) {
      say("보관했습니다. 기록은 계속 볼 수 있습니다.");
      await refresh();
    }
  }

  // Said beside the box, because the page message is out of sight there.
  function registered(text) { $("register-result").textContent = text; }

  // The Windows folder window; the list in the page is only for a computer that cannot show it.
  async function chooseFolder() {
    $("browse-open").disabled = true;
    registered("폴더 선택 창을 열었습니다. 보이지 않으면 작업 표시줄을 확인하세요.");
    const result = await call("POST", "/api/folder", {});
    $("browse-open").disabled = false;
    if (stopped || result.code === "network") return;
    if (result.code === "folder_window_unavailable") { registered("폴더 선택 창을 열 수 없어 목록으로 보여 줍니다."); return browseTo(""); }
    if (!result.ok) { registered(MESSAGES[result.code] || "폴더를 고르지 못했습니다."); return; }
    if (!result.data.path) { registered("폴더를 고르지 않았습니다."); return; }
    cancelReconnect();
    $("register-path").value = result.data.path;
    registered("폴더를 골랐습니다. 추가를 누르면 프로젝트로 등록합니다.");
  }

  async function browseTo(path) {
    const query = path ? "?path=" + encodeURIComponent(path) : "";
    const data = await api("GET", "/api/browse" + query);
    if (!data || stopped) return;
    $("browse-path").textContent = data.path;
    const list = $("browse-list");
    list.replaceChildren();
    if (data.parent) {
      const up = item("li");
      up.append(button("위 폴더", () => browseTo(data.parent)));
      list.append(up);
    }
    for (const entry of data.entries) {
      const row = item("li");
      const full = data.path.replace(/[\\/]+$/, "") + "\\" + entry.name;
      row.append(item("span", "", entry.name + (entry.link ? " (링크)" : "")));
      if (!entry.link) {
        row.append(button("열기", () => browseTo(full)),
          button("이 폴더 사용", () => { cancelReconnect(); $("register-path").value = full; }));
      }
      list.append(row);
    }
  }

  function bind() {
    $("register-path").addEventListener("input", cancelReconnect);
    $("register-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      cancelReconnect();
      registered("");
      const path = $("register-path").value.trim();
      if (!path) { registered("추가할 폴더를 고르거나 경로를 입력하세요."); return; }
      const answer = await call("POST", "/api/projects", { path });
      if (stopped) return;
      if (!answer.ok) { if (answer.code !== "network") registered(MESSAGES[answer.code] || "프로젝트를 추가하지 못했습니다."); return; }
      const status = answer.data.status;
      if (status === "reconnect_suggested") registered("이미 등록된 프로젝트가 옮겨진 것 같습니다. 목록에서 다시 연결하세요.");
      else if (status === "identity_unknown") registered("폴더 식별 정보를 읽을 수 없어 기존 항목과 합치지 않았습니다.");
      else {
        // An added folder leaves the box empty for the next one; the cases above still need the path.
        if ($("register-path").value.trim() === path) $("register-path").value = "";
        registered(status === "existing" ? "이미 등록된 프로젝트입니다." : "추가했습니다. 다른 폴더도 이어서 추가할 수 있습니다.");
      }
      await refresh();
    });
    $("default-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      if (await api("POST", "/api/settings", { default_folder: $("default-folder").value.trim() })) registered("폴더 찾아보기를 시작할 위치를 저장했습니다.");
    });
    $("browse-open").addEventListener("click", chooseFolder);
    $("reconnect-confirm-yes").addEventListener("click", () => {
      if (pendingReconnect && !$("reconnect-confirm").hidden) return reconnectProject(pendingReconnect, true);
    });
    $("reconnect-confirm-no").addEventListener("click", () => { cancelReconnect(); say("다시 연결을 취소했습니다."); });
    $("detail-close").addEventListener("click", closeDetail);
    $("end-session").addEventListener("click", () => api("POST", "/api/session/end", {}));
    $("policy-save").addEventListener("click", savePolicy);
    $("policy-designate-save").addEventListener("click", () => designatePolicy());
    $("policy-designate-clear").addEventListener("click", () => { $("policy-path").value = ""; return designatePolicy(null); });
    $("routing-save").addEventListener("click", saveRouting);
    $("routing-preview").addEventListener("click", previewRouting);
    $("install-preview").addEventListener("click", previewInstall);
    $("ai-preview").addEventListener("click", previewAi);
    $("ai-approve").addEventListener("click", approveAi);
    $("stop-lounge").addEventListener("click", () => api("POST", "/api/lounge/stop", {}));
  }

  async function start() {
    const params = new URLSearchParams(window.location.search);
    const token = params.get("launch");
    if (params.has("launch")) history.replaceState(null, "", "/");
    // An explicit launch token that cannot be exchanged ends this tab's state, even when an
    // older proof is still stored: no protected request follows a failed exchange.
    if (params.has("launch") && !(token && await exchange(token))) { showReopen(); return; }
    if (!proof()) { showReopen(); return; }
    $("app").hidden = false;
    $("end-session").hidden = false;
    $("stop-lounge").hidden = false;
    bind();
    await refresh();
    await loadProviders();
  }

  // What the other pages of the lounge share: one session, one way to call, one way to stop.
  window.batonLounge = { call, api, say, item, button, select, shortId, MESSAGES, STATE_LABELS, PROVIDER_STATES, AI_ERRORS,
    stopped: () => stopped, onStop: (hook) => stopHooks.push(hook), onProjects: (hook) => projectHooks.push(hook) };

  start();
})();
