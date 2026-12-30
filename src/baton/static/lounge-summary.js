"use strict";
// A short summary by an AI, only when asked for and only of what the page shows (LOUNGE-WORK-001 AC-08).
(function () {
  const lounge = window.batonLounge;
  const $ = (id) => document.getElementById(id);
  const { say, call, reason, base } = lounge;
  let plan = null;
  let following = null;

  Object.assign(lounge.MESSAGES, {
    summary_nothing: "요약할 작업이 없습니다.",
    summary_changed: "확인한 뒤 작업 상태가 바뀌어 보내지 않았습니다. 다시 눌러 주세요.",
    summary_ai_disabled: "이 프로젝트 설정에서 Claude를 꺼 두어 요약하지 않습니다.",
    summary_busy: "이 프로젝트의 요약을 이미 기다리고 있습니다.",
  });

  function show(title, text, sendable) {
    $("summary-title").textContent = title;
    $("summary-prompt").textContent = text;
    $("summary-prompt").hidden = !text;
    $("summary-send").hidden = !sendable;
    $("summary-plan").hidden = false;
  }

  function close() {
    plan = null;
    following = null;
    $("summary-plan").hidden = true;
    $("summary-prompt").textContent = "";
  }

  const problem = (code) => lounge.AI_ERRORS[code] || reason(code);

  async function preview() {
    close();
    const project = lounge.current();
    if (!project) return;
    say("Claude의 로그인과 과금 설정을 확인하는 중입니다…");
    const result = await call("POST", base(project) + "/summary-preview", {});
    if (lounge.stopped() || project !== lounge.current()) return;
    say("");
    if (!result.ok) { if (result.code !== "network") say(reason(result.code)); return; }
    const data = result.data;
    if (!data.confirmation) { say("요약을 요청할 수 없습니다: " + problem(data.check.error)); return; }
    plan = { project, body: { revision: data.revision, confirmation: data.confirmation } };
    show("아래 내용만 보냅니다. 파일은 보내지 않으며 Claude 구독 한도를 조금 씁니다.", data.prompt, true);
  }

  async function send() {
    const target = plan;
    if (!target) return;
    plan = null;
    show("요약을 기다리는 중입니다…", "", false);
    const result = await call("POST", base(target.project) + "/summary", target.body);
    if (lounge.stopped()) return;
    if (!result.ok || !result.data.operation) { close(); if (result.code !== "network") say(reason(result.code)); return; }
    const operation = result.data.operation;
    following = operation;
    while (!lounge.stopped() && following === operation) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      if (lounge.stopped() || following !== operation) return;
      const answer = await call("GET", base(target.project) + "/operations/" + encodeURIComponent(operation));
      if (lounge.stopped() || following !== operation) return;
      if (!answer.ok && answer.code === "network") continue;
      if (answer.ok && answer.data.state === "running") continue;
      const done = answer.ok ? answer.data.result : null;
      following = null;
      if (done && done.text) show("Claude의 요약입니다. 틀릴 수 있으니 결정은 아래 항목을 보고 하세요.", done.text, false);
      else show("요약을 받지 못했습니다: " + problem(done ? done.error : answer.code), "", false);
    }
  }

  $("summary-preview").addEventListener("click", preview);
  $("summary-send").addEventListener("click", send);
  $("summary-cancel").addEventListener("click", close);
  for (const id of ["menu-home", "menu-report"]) $(id).addEventListener("click", close);
  lounge.onStop(() => { close(); $("summary-title").textContent = ""; });
})();
