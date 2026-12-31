"use strict";
// The home page: what waits, the latest notices, what is due and the way to every main function (LOUNGE-WORK-001 AC-02).
(function () {
  const lounge = window.batonLounge;
  const words = window.batonWords;
  const $ = (id) => document.getElementById(id);
  const { item, button, say, call, reason } = lounge;
  const AI = { codex: "Codex", claude: "Claude", antigravity: "Antigravity" };
  const KIND = { group: " (묶음)", experiment: " (실험)" };
  const PING = { SENT: "보냄", INTENT: "보내는 중", WOULD_PING: "시험만 함", DUPLICATE: "이미 보냄", PENDING: "대기", MISSING: "실행되지 않음", DISABLED: "꺼짐", LIMITED: "한도에 걸림",
    BLOCKED_AUTH: "로그인 필요", BLOCKED_BILLING: "과금 설정 때문에 멈춤", BLOCKED_SKILLS: "승인하지 않은 스킬 때문에 멈춤", SKIPPED_EARLY: "너무 일러 건너뜀", SKIPPED_LATE: "늦어서 건너뜀", FAILED: "실패", UNKNOWN: "결과 모름" };

  const count = (value) => (typeof value === "number" ? value + "건" : "알 수 없음");

  function ago(seconds) {
    if (!seconds) return "시각 모름";
    const minutes = Math.floor((Date.now() / 1000 - seconds) / 60);
    if (minutes < 1) return "방금";
    if (minutes < 60) return minutes + "분 전";
    if (minutes < 24 * 60) return Math.floor(minutes / 60) + "시간 전";
    return new Date(seconds * 1000).toLocaleDateString("ko-KR", { month: "long", day: "numeric" });
  }

  function due(seconds) {
    const at = new Date(seconds * 1000);
    const days = Math.round((new Date(at).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000);
    const day = days === 0 ? "오늘" : days === 1 ? "내일" : at.toLocaleDateString("ko-KR", { month: "long", day: "numeric" });
    return day + " " + at.toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", hour12: false });
  }

  // Never the page of the project that was open before.
  async function go(projectId, view) {
    const current = lounge.current();
    if (current && current.project_id === projectId) return lounge.show(view);
    const picked = await lounge.select(projectId);
    if (picked && lounge.current() && lounge.current().project_id === projectId) await lounge.show(view);
  }

  function noticeRow(notice) {
    const row = item("li", notice.open ? "open" : "");
    const what = notice.reason ? words.reason[notice.reason] || words.state[notice.state] || "확인이 필요합니다" : words.state[notice.state] || notice.state;
    const text = item("div", "what");
    text.append(item("span", "project", notice.project), item("span", "", notice.name + (KIND[notice.kind] || "") + ": " + what));
    row.append(text, item("span", "muted", ago(notice.at)));
    row.append(button(notice.open ? "결정하기" : "보기", () => go(notice.project_id, "report"), notice.open ? "primary" : ""));
    return row;
  }

  function dueText(entry) {
    if (entry.kind === "resume") return entry.project + "의 " + entry.name + ": 한도가 풀리면 이어서 실행";
    if (entry.kind === "chats") return "채팅 기록 모으고 분석";
    if (entry.kind === "reset") return (AI[entry.provider] || entry.provider) + " 사용 한도 초기화 예상";
    const today = Object.entries(entry.today).map(([name, state]) => (AI[name] || name) + " " + (PING[state] || state));
    return "구독 한도 시간 맞추기 (" + entry.providers.map((name) => AI[name] || name).join(", ") + ")" + (today.length ? ", 오늘 결과: " + today.join(", ") : "");
  }

  function schedule(data) {
    const rows = data.schedule.map((entry) => {
      const row = item("li");
      row.append(item("span", "at", due(entry.at)), item("span", "what", dueText(entry)));
      return row;
    });
    for (const project of data.projects.filter((row) => row.queued && !row.worker)) {
      const row = item("li");
      row.append(item("span", "at", "시작 안 함"), item("span", "what", project.name + ": 기다리는 작업 " + project.queued + "건, 동시 실행 창이 꺼져 있음"),
        button("켜러 가기", () => go(project.project_id, "tasks")));
      rows.push(row);
    }
    $("home-schedule").replaceChildren(...rows);
    $("home-schedule-empty").hidden = rows.length !== 0;
    $("home-quota").textContent = { off: "매일 07:00과 12:05에 구독 한도 시간을 맞추는 기능은 꺼져 있습니다.", trial: "구독 한도 시간 맞추기는 시험 모드라 실제로 보내지 않습니다.",
      unreadable: "구독 한도 시간 맞추기의 기록을 읽지 못했습니다.", on: "실제로 실행되려면 Windows 작업 스케줄러에도 등록되어 있어야 합니다." }[data.quota] || "";
  }

  function projectCard(row) {
    const card = item("article", "card" + (row.decisions ? " waiting" : ""));
    card.append(item("h3", "", row.name), item("p", "muted", row.path));
    if (row.record === "inactive") {
      card.append(item("p", "readonly", (lounge.STATE_LABELS[row.state] || row.state) + ": 설정에서 다시 연결하세요."),
        button("설정 열기", () => lounge.show("settings")));
      return card;
    }
    if (row.record === "none") card.append(item("p", "muted", "아직 맡긴 작업이 없습니다."));
    else if (row.record === "unreadable") card.append(item("p", "readonly", "작업 기록을 읽지 못해 상태를 알 수 없습니다."));
    else {
      const list = item("dl", "counts");
      for (const [name, value] of [["결정할 일", row.decisions], ["실행 중", row.running], ["실행 대기", row.queued]]) {
        const pair = item("div");
        pair.append(item("dt", "", name), item("dd", "", count(value)));
        list.append(pair);
      }
      card.append(list);
    }
    const actions = item("div", "row");
    actions.append(button(row.decisions ? "보고 " + row.decisions + "건 보기" : "보고함", () => go(row.project_id, "report"), row.decisions ? "primary" : ""),
      button("새 대화", () => go(row.project_id, "session")), button("작업 맡기기", () => go(row.project_id, "tasks")),
      button("설정", () => go(row.project_id, "settings")));
    card.append(actions);
    return card;
  }

  async function connections() {
    const result = await call("GET", "/api/providers");
    if (lounge.stopped() || !result.ok) return;
    $("home-ai").replaceChildren(...result.data.providers.map((value) => {
      const row = item("li");
      row.append(item("span", "what", value.label), item("span", "state " + (value.state || "unknown"), lounge.PROVIDER_STATES[value.state] || "아직 확인 안 함"));
      return row;
    }));
  }

  async function load() {
    const result = await call("GET", "/api/overview");
    if (lounge.stopped()) return;
    if (!result.ok) { if (result.code !== "network") say(reason(result.code)); return; }
    const data = result.data;
    const total = data.projects.reduce((sum, row) => sum + (row.decisions || 0), 0);
    const unread = data.projects.filter((row) => row.record === "unreadable").length;
    $("home-title").textContent = (total ? "결정할 일이 " + total + "건 있습니다" : "결정할 일이 없습니다")
      + (unread ? " (읽지 못한 프로젝트 " + unread + "개 제외)" : "");
    $("home-notices").replaceChildren(...data.notices.map(noticeRow));
    $("home-notices-empty").hidden = data.notices.length !== 0;
    schedule(data);
    $("home-projects").replaceChildren(...data.projects.map(projectCard));
    $("home-empty").hidden = data.projects.length !== 0;
    await connections();
  }

  lounge.opened.home = load;
  for (const view of ["session", "tasks", "report", "chats", "skills", "settings"]) $("go-" + view).addEventListener("click", () => lounge.show(view));
  $("go-connect").addEventListener("click", async () => { await lounge.show("settings"); $("register-path").focus(); });
  $("go-keys").addEventListener("click", () => lounge.openKeys());
  $("home-refresh").addEventListener("click", load);
  $("home-ai-settings").addEventListener("click", () => lounge.show("settings"));
  lounge.onStop(() => {
    for (const id of ["home-notices", "home-schedule", "home-projects", "home-ai"]) $(id).replaceChildren();
    for (const id of ["home-title", "home-quota"]) $(id).textContent = "";
  });
})();
