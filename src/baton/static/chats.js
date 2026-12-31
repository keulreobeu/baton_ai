"use strict";
// The kept AI chats: what was talked about, found, solved and decided (LOUNGE-CHATS-001).
// Everything goes in as text. What an AI wrote is marked as such, and the chat it came from can be opened.
(function () {
  const lounge = window.batonPage || window.batonLounge;  // the page on its own, or a page of the lounge
  const $ = (id) => document.getElementById(id);
  const { item, button, say, call, reason } = lounge;
  const AI = { claude: "Claude", codex: "Codex", antigravity: "Antigravity", copilot: "Copilot" };
  const SOURCE = { none: "이 PC에 기록 없음", unreadable: "읽지 못함" };
  const PAGE = 14;
  const STEP = 2000;
  let data = null;
  let limit = PAGE;
  let plan = null;
  let day = null;      // the day that is open
  let polling = false;
  let after = null;    // what to plan when the collection ends

  Object.assign(lounge.MESSAGES, {
    chats_busy: "이미 모으거나 분석하는 중입니다. 다른 창에서 하는 중일 수도 있습니다.",
    chats_plan_changed: "확인한 내용이 만료됐습니다. 다시 눌러 주세요.",
    chats_time_invalid: "시각을 확인하세요.",
    chats_import_missing: "그 폴더에서 예전에 모은 기록(chats.sqlite)을 찾지 못했습니다.",
    chats_import_unreadable: "예전에 모은 기록을 읽지 못했습니다.",
    chats_stopping: "화면의 서버가 꺼져서 멈췄습니다.",
    chats_daily_off: "매일 실행을 꺼서 멈췄습니다.",
    chats_talk_missing: "그 대화를 찾지 못했습니다.",
    chats_item_missing: "그 문제를 찾지 못했습니다.",
  });

  const problem = (code) => lounge.AI_ERRORS[code] || reason(code);
  const time = (seconds) => new Date(seconds * 1000).toLocaleString("ko-KR", { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  const clock = (ms) => new Date(ms).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", hour12: false });
  // A plain date, so the time zone of the browser cannot move it.
  const date = (value) => new Date(value + "T00:00:00").toLocaleDateString("ko-KR", { month: "long", day: "numeric", weekday: "short" });

  async function ask(method, path, body) {
    const result = await call(method, path, body);
    if (lounge.stopped()) return null;
    if (result.ok) return result.data;
    if (result.code !== "network") say(problem(result.code));
    return null;
  }

  function screen(name) {
    for (const id of ["all", "day", "talk"]) $("chats-" + id).hidden = id !== name;
  }

  function status() {
    const { job, collected, analysed, daily } = data;
    const busy = job.state !== "idle";
    for (const id of ["chats-run", "chats-collect", "chats-send", "chats-day-run"]) $(id).disabled = busy;
    const told = [];
    if (job.state === "collecting") told.push("대화를 모으는 중입니다…");
    else if (job.state === "analysing") told.push("Claude가 분석하는 중입니다. " + job.total + "묶음 가운데 " + job.done + "묶음 끝남");
    else {
      if (job.error && !(analysed && analysed.error === job.error)) told.push("마지막 실행이 끝나지 못했습니다: " + problem(job.error));
      told.push(collected ? "마지막으로 모은 때: " + time(collected.at) : "아직 모은 적이 없습니다. 이 PC의 Claude Code, Codex, Antigravity, Orca 대화를 읽어 옵니다.");
      if (analysed) told.push("마지막 분석: " + time(analysed.at) + (analysed.error ? ", 멈춘 이유: " + problem(analysed.error) : ""));
    }
    $("chats-state").textContent = told.join(" · ");
    $("chats-sources").replaceChildren(...(collected ? collected.sources : []).map((row) => item("li", "", row.name + ": "
      + (SOURCE[row.state] || "새 메시지 " + row.new + "건" + (row.unreadable ? ", 읽지 못한 파일 " + row.unreadable + "개" : "")))));
    $("chats-daily-about").textContent = (daily.enabled && daily.next ? "다음 실행: " + time(daily.next) + ". " : "")
      + "켜 두면 확인을 묻지 않고 Claude 구독 한도를 씁니다. "
      + (lounge.keepOpen || "라운지가 켜져 있어야 하며, 꺼져 있던 시각의 실행은 다시 열 때 한 번 합니다.");
  }

  function dayRow(row) {
    const line = item("li");
    const what = item("div", "what");
    what.append(item("span", "project", row.projects.join(", ")),
      item("span", "", "대화 " + row.talks + "개, 내가 쓴 메시지 " + row.inputs + "개 ("
        + Object.entries(row.providers).map(([name, count]) => (AI[name] || name) + " " + count).join(", ") + ")"));
    if (row.analysed) what.append(item("div", "", "문제 " + row.problems + "건" + (row.open ? " (미해결 " + row.open + "건)" : "") + ", 결정 " + row.decisions + "건"));
    if (row.waiting) what.append(item("div", "muted", "분석 안 한 메시지 " + row.waiting + "개"));
    line.append(item("span", "at", date(row.day)), what, button("보기", () => openDay(row.day)));
    return line;
  }

  function mark(entry, state) {
    return async () => {
      if (await ask("POST", "/api/chats/problem", { id: entry.id, state })) await (day && !$("chats-day").hidden ? openDay(day) : load());
    };
  }

  function sideRow(entry, open) {
    const line = item("li");
    const what = item("div", "what");
    what.append(item("span", "project", entry.project + ", " + date(entry.day)), item("span", "", entry.text));
    line.append(what);
    if (entry.session) line.append(button("대화", () => openTalk(entry.session, entry.day)));
    if (open) line.append(button("해결됨", mark(entry, "resolved")));
    return line;
  }

  function render() {
    status();
    if (document.activeElement !== $("chats-daily-time")) $("chats-daily-time").value = data.daily.time;
    $("chats-days").replaceChildren(...data.days.slice(0, limit).map(dayRow));
    $("chats-days-empty").hidden = data.days.length !== 0;
    $("chats-more").hidden = data.days.length <= limit;
    $("chats-open").replaceChildren(...data.open.map((entry) => sideRow(entry, true)));
    $("chats-open-empty").hidden = data.open.length !== 0;
    $("chats-decisions").replaceChildren(...data.decisions.map((entry) => sideRow(entry, false)));
    $("chats-decisions-empty").hidden = data.decisions.length !== 0;
  }

  async function load() {
    const fresh = await ask("GET", "/api/chats");
    if (!fresh) return false;
    data = fresh;
    render();
    if (data.job.state !== "idle") follow();
    return true;
  }

  async function follow() {
    if (polling) return;
    polling = true;
    try {
      while (!lounge.stopped()) {
        await new Promise((resolve) => setTimeout(resolve, STEP));
        if (lounge.stopped()) return;
        const result = await call("GET", "/api/chats");
        if (lounge.stopped()) return;
        if (!result.ok) { if (result.code === "network") continue; break; }
        data = result.data;
        render();
        if (data.job.state === "idle") break;
      }
    } finally { polling = false; }
    const next = after;
    after = null;
    if (day && !$("chats-day").hidden) await openDay(day);
    if (next && data && !data.job.error) await preview(next);
  }

  function closePlan() {
    plan = null;
    $("chats-plan").hidden = true;
    $("chats-plan-text").textContent = "";
  }

  async function collect(next) {
    closePlan();
    say("");
    if (!(await ask("POST", "/api/chats/collect", {}))) return;
    after = next;
    await load();
    if (data && data.job.state === "idle" && !polling && after) { after = null; await preview(next); }
  }

  async function preview(body) {
    closePlan();
    say("Claude의 로그인과 과금 설정을 확인하는 중입니다…");
    const found = await ask("POST", "/api/chats/plan", body);
    if (!found) return;
    say("");
    if (!found.requests) { say((body.day ? "이 날에는 새로 분석할 Claude 대화가 없습니다." : "최근 " + data.window + "일에 새로 분석할 Claude 대화가 없습니다.")
      + (found.settling ? " 아직 진행 중일 수 있는 메시지 " + found.settling + "개는 30분 동안 새 말이 없으면 분석합니다." : "")); return; }
    if (!found.revision) { say("분석을 시작할 수 없습니다: " + problem(found.error)); return; }
    plan = found.revision;
    $("chats-plan-title").textContent = "내가 쓴 메시지 " + found.messages + "개와 답변을 Claude(" + found.model + ")에 " + found.requests + "번에 나눠 보냅니다";
    $("chats-plan-parts").replaceChildren(...found.parts.map((part) => item("li", "", date(part.day) + " " + part.project + ": 메시지 " + part.messages + "개")),
      item("li", "", "모두 " + found.chars.toLocaleString("ko-KR") + "자이며 Claude 구독 한도를 씁니다. 비밀번호와 키처럼 보이는 글은 가렸지만 완전하지는 않습니다."),
      ...(found.requests > 1 ? [item("li", "", "앞 묶음에서 찾은 미해결 문제는 같은 프로젝트의 다음 묶음에 한 줄씩 함께 보냅니다.")] : []),
      ...(found.left ? [item("li", "", "나머지 메시지 " + found.left + "개는 다음 번에 분석합니다.")] : []));
    $("chats-plan-text").textContent = found.text;
    $("chats-plan").hidden = false;
  }

  async function send() {
    const revision = plan;
    if (!revision) return;
    closePlan();
    if (await ask("POST", "/api/chats/analyse", { revision })) await load();
  }

  function found(entry) {
    const line = item("li");
    if (entry.kind === "problem") line.append(item("span", "state " + entry.state, entry.state === "resolved" ? "해결" : "미해결"), " ");
    line.append(item("span", "", entry.text));
    if (entry.how) line.append(item("div", "muted", "해결: " + entry.how + (entry.resolved_day && entry.resolved_day !== day ? " (" + date(entry.resolved_day) + ")" : "")));
    if (entry.session) line.append(button("대화", () => openTalk(entry.session, day)));
    if (entry.kind === "problem") line.append(button(entry.state === "open" ? "해결됨" : "미해결로", mark(entry, entry.state === "open" ? "resolved" : "open")));
    return line;
  }

  function section(card, name, rows) {
    if (!rows.length) return;
    const list = item("ul", "found");
    list.append(...rows);
    card.append(item("h4", "", name), list);
  }

  function projectCard(row) {
    const card = item("article", "card");
    card.append(item("h3", "", row.project));
    for (const text of row.summaries) card.append(item("p", "", text));
    if (!row.summaries.length) card.append(item("p", "muted", "아직 분석하지 않았습니다."));
    section(card, "발견한 문제", row.items.filter((entry) => entry.kind === "problem").map(found));
    section(card, "정한 것", row.items.filter((entry) => entry.kind === "decision").map(found));
    section(card, "나눈 이야기", row.items.filter((entry) => entry.kind === "topic").map(found));
    section(card, "대화", row.talks.map((talk) => {
      const line = item("li");
      line.append(item("span", "", clock(talk.first) + " " + (AI[talk.provider] || talk.provider) + ", 메시지 " + talk.inputs + "개: " + talk.title),
        button("보기", () => openTalk(talk.id, day)));
      return line;
    }));
    return card;
  }

  async function openDay(value) {
    const shown = await ask("GET", "/api/chats/day/" + encodeURIComponent(value));
    if (!shown) return;
    day = value;
    $("chats-day-title").textContent = date(value);
    $("chats-day-projects").replaceChildren(...shown.projects.map(projectCard));
    $("chats-day-run").hidden = !shown.projects.some((row) => row.talks.some((talk) => talk.provider === "claude" && talk.waiting));
    screen("day");
  }

  let back = "all";
  async function openTalk(id, value) {
    const talk = await ask("GET", "/api/chats/day/" + encodeURIComponent(value) + "/" + encodeURIComponent(id));
    if (!talk) return;
    back = $("chats-day").hidden ? "all" : "day";
    $("chats-talk-title").textContent = date(value) + " " + talk.project + " (" + (AI[talk.provider] || talk.provider) + ")";
    $("chats-talk-about").textContent = talk.folder + (talk.more ? " · 앞의 " + talk.messages.length + "개만 보입니다." : "");
    $("chats-talk-said").replaceChildren(...talk.messages.map((said) => {
      const line = item("li", said.person ? "person" : "");
      line.append(item("b", "", clock(said.at) + " " + (said.role === "assistant" ? AI[talk.provider] || "AI" : said.person ? "나" : "자동 메시지 또는 확인 안 됨")), item("span", "", said.text));
      return line;
    }));
    screen("talk");
  }

  lounge.opened.chats = async () => {
    day = null;
    limit = PAGE;
    closePlan();
    screen("all");
    if (await load()) $("chats-daily-on").checked = data.daily.enabled;
  };
  $("chats-run").addEventListener("click", () => collect({}));
  $("chats-collect").addEventListener("click", () => collect(null));
  $("chats-send").addEventListener("click", send);
  $("chats-cancel").addEventListener("click", closePlan);
  $("chats-more").addEventListener("click", () => { limit += PAGE * 2; render(); });
  $("chats-back").addEventListener("click", async () => { day = null; screen("all"); await load(); });
  $("chats-talk-back").addEventListener("click", () => screen(back));
  $("chats-day-run").addEventListener("click", () => preview({ day }));
  $("chats-daily").addEventListener("submit", async (event) => {
    event.preventDefault();
    const enabled = $("chats-daily-on").checked;
    const saved = await ask("POST", "/api/chats/daily", { enabled, time: $("chats-daily-time").value });
    if (!saved) return;
    await load();
    say(enabled ? "매일 " + saved.time + "에 모으고 분석합니다." : "매일 실행을 껐습니다.");
  });
  $("chats-import-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    say("예전에 모은 기록을 읽는 중입니다…");
    const done = await ask("POST", "/api/chats/import", { path: $("chats-import-path").value.trim() });
    if (!done) return;
    await load();
    say("예전 기록에서 새 메시지 " + done.new + "건을 가져왔습니다.");
  });
  lounge.onStop(() => {
    data = null;
    closePlan();
    for (const id of ["chats-days", "chats-open", "chats-decisions", "chats-day-projects", "chats-talk-said", "chats-sources", "chats-plan-parts"]) $(id).replaceChildren();
    for (const id of ["chats-state", "chats-day-title", "chats-talk-title", "chats-talk-about", "chats-plan-title"]) $(id).textContent = "";
  });
})();
