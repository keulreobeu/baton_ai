"use strict";
// The chat page without the lounge (LOUNGE-CHATS-001 AC-08): the few helpers chats.js needs, bound to this page's own address.
(function () {
  const token = document.querySelector('meta[name="csrf-token"]').content;
  const MESSAGES = { ai_delivery_not_configured: "이 화면에는 AI 요청 전달이 구성되어 있지 않습니다.", path_invalid: "경로를 확인하세요. 전체 경로를 입력해야 합니다." };
  // The codes a check or a request can end with (ai_delivery.py), in the lounge's words.
  const AI_ERRORS = {
    cli_not_found: "Claude CLI를 찾지 못함", cli_failed: "CLI 실행 실패", cli_reported_error: "CLI가 오류를 보고함", cli_stopped: "실행이 중단됨",
    timeout: "시간 초과", reply_unrecognized: "답을 해석할 수 없음", internal_error: "내부 오류",
    billing_blocked: "구독이 아닌 과금 경로 설정이 있어 보내지 않음", auth_not_confirmed: "보내기 직전 구독 로그인을 확인하지 못해 보내지 않음",
    cli_controls_unsupported: "설치된 CLI가 필요한 제한 옵션을 지원하지 않아 보내지 않음", cli_controls_unknown: "CLI 도움말을 확인하지 못해 보내지 않음",
    cli_version_unknown: "CLI 버전을 확인하지 못해 보내지 않음", cli_check_failed: "보내기 전 확인을 실행하지 못해 보내지 않음",
    host_changed: "확인한 뒤 CLI의 버전이나 설정이 바뀌어 보내지 않음",
  };

  function item(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(label, handler) {
    const node = item("button", "", label);
    node.type = "button";
    node.addEventListener("click", handler);
    return node;
  }

  const say = (text) => { document.getElementById("message").textContent = text || ""; };

  async function call(method, path, body) {
    const options = { method, headers: { "X-Baton-CSRF": token }, credentials: "same-origin", cache: "no-store" };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    let response;
    let data = null;
    // The page's own address holds its secret; a path from the root would leave it.
    try { response = await fetch(path.slice(1), options); } catch (e) {
      say("화면의 서버와 연결할 수 없습니다. baton chats를 다시 실행하세요.");
      return { ok: false, code: "network" };
    }
    try { data = await response.json(); } catch (e) { data = null; }
    return response.ok ? { ok: true, data } : { ok: false, code: (data && data.error) || "failed", data };
  }

  window.batonPage = { item, button, say, call, MESSAGES, AI_ERRORS, opened: {}, stopped: () => false, onStop: () => {},
    reason: (code) => MESSAGES[code] || "요청을 처리하지 못했습니다. (" + code + ")",
    keepOpen: "이 화면을 연 baton chats가 켜져 있어야 하며, 꺼져 있던 시각의 실행은 다시 열 때 한 번 합니다." };
  document.addEventListener("DOMContentLoaded", () => window.batonPage.opened.chats());
})();
