"use strict";
// Skills that wait for an answer, that nobody approved yet, and that are approved (SKILL-GUARD-001 AC-08).
// File names and text of an unknown skill go in as text only.
(function () {
  const lounge = window.batonLounge;
  const $ = (id) => document.getElementById(id);
  const { item, button, say, call, reason, base } = lounge;
  const RULES = {
    program: "실행 파일", archive: "압축 파일", packages: "딸려 온 외부 패키지 폴더", test_file: "테스트 파일이나 테스트 설정", install_script: "설치할 때 저절로 도는 명령",
    hook: "훅, 플러그인, MCP 설정", agent_file: "AI 지시 파일", link: "다른 곳을 가리키는 링크", repository: "Git 저장소가 통째로 들어 있음", special_file: "일반 파일이 아닌 것",
    command_on_load: "스킬을 읽는 순간 실행되는 명령", all_commands: "모든 명령을 묻지 않고 허용", hidden_text: "보이지 않는 문자", encoded: "인코딩해 숨긴 데이터", other_folders: "다른 폴더의 스킬 연결", front_matter: "읽기 어렵게 쓴 스킬 설정", broken_text: "다 검사하지 못한 글 파일",
    script: "스크립트", address: "외부 주소", install_command: "설치나 내려받기 명령", runs_code: "코드를 실행하는 부분", secret_place: "비밀값이 있는 곳을 언급", lookalike: "비슷하게 생긴 다른 글자",
    long_line: "사람이 읽기 어려운 긴 줄", unread: "검사하지 못한 파일", same_name: "같은 이름의 승인한 스킬이 다른 곳에서 왔음", linked_place: "링크로 연결된 스킬", more: "더 있음",
  };
  const STATES = { unknown: "승인한 적 없음", changed: "승인 뒤 바뀜", unreadable: "읽지 못함", approved: "승인함", baton: "BATON에 들어 있는 스킬" };
  const HOSTS = [["claude", "Claude"], ["codex", "Codex, Antigravity"]];
  let project = null;
  let rows = [];

  Object.assign(lounge.MESSAGES, {
    skills_unreadable: "스킬 폴더를 읽지 못했습니다. 읽지 못한 스킬은 승인하지 않은 것으로 봅니다.",
    skills_record_unreadable: "스킬 승인 기록을 읽지 못했습니다.",
    skill_unknown: "이 스킬이 목록에 없습니다. 새로 고침을 누르세요.",
    skill_choice_required: "승인할 스킬을 하나 이상 고르세요.",
    skill_source_invalid: "GitHub 저장소는 owner/repository로, 커밋은 40자로 적어 주세요.",
    skill_fetch_failed: "스킬을 받지 못했습니다. 저장소 이름과 네트워크를 확인하세요. 비공개 저장소는 폴더로 받아 주세요.",
    skill_not_found: "그곳에 SKILL.md가 없습니다.",
    skill_path_required: "저장소에 스킬이 여러 개 있습니다. 스킬 폴더를 골라 적어 주세요.",
    skill_name_invalid: "스킬 이름으로 쓸 수 없는 폴더 이름입니다.",
    skill_file_name_unsafe: "폴더 밖에 쓰거나 다른 파일로 바뀔 수 있는 파일 이름이 있어 받지 않았습니다.",
    skill_has_links: "링크나 다른 저장소가 들어 있어 받지 않았습니다.",
    skill_too_large: "스킬이 너무 큽니다.",
    skill_store_failed: "파일을 쓰지 못했습니다. 백신이 막았을 수 있습니다.",
    skill_changed_since_shown: "확인한 뒤 내용이 바뀌어 승인하지 않았습니다. 다시 확인하세요.",
    skill_exceptions_required: "예외로 승인할 항목을 모두 확인하고 표시해 주세요.",
    skill_exception_unknown: "없는 항목입니다. 새로 고침을 누르세요.",
    skill_host_invalid: "설치할 AI를 고르세요.",
    skill_place_is_link: "설치할 폴더가 링크라서 설치하지 않았습니다.",
    skill_conflict: "같은 이름의 승인하지 않은 스킬이 이미 있어 덮어쓰지 않았습니다.",
  });

  const label = (rule) => RULES[rule] || rule;
  const line = (found) => found.rule === "more" ? label(found.path) + " " + found.detail + " 더 있음" : label(found.rule) + ": " + found.path + (found.line ? " " + found.line + "줄" : "") + (found.detail ? " (" + found.detail + ")" : "");

  function check(text, value) {
    const box = item("input");
    box.type = "checkbox";
    box.value = value;
    const whole = item("label");
    whole.append(box, " " + text);
    return { box, whole };
  }

  const failed = (result) => {
    if (result.code === "network") return;
    const where = (result.data && result.data.where) || [];
    say(reason(result.code) + (where.length ? " " + where.join(", ") : ""));
  };

  function waitingCard(skill) {
    const card = item("section", "card waiting");
    card.append(item("h2", "", skill.name), item("p", "muted", skill.source + (skill.version ? " " + skill.version : "")));
    const boxes = [];
    const no = button("버리기", async () => {
      const result = await call("POST", base(project) + "/skills-answer", { id: skill.id, answer: "discard" });
      if (!result.ok) { failed(result); return; }
      await load();
      say(skill.name + " 스킬을 버렸습니다.");
    });
    const row = item("div", "row");
    if (skill.state === "damaged") {
      card.append(item("p", "readonly", "받은 뒤 파일이 바뀌거나 없어졌습니다. 백신이 지웠을 수 있습니다. 설치하지 마세요."));
      row.append(no);
      card.append(row);
      return card;
    }
    const refused = skill.findings.filter((found) => found.refused);
    const others = skill.findings.filter((found) => !found.refused);
    if (refused.length) {
      card.append(item("h3", "", "막은 항목 " + refused.length + "개. 필요한 것이 맞을 때만 하나씩 표시하세요."));
      for (const found of refused) { const one = check(line(found), found.id); boxes.push(one.box); const row = item("div"); row.append(one.whole); card.append(row); }
    }
    if (others.length) {
      card.append(item("h3", "", "확인할 항목"));
      const list = item("ul", "facts");
      for (const found of others) list.append(item("li", "", line(found)));
      card.append(list);
    }
    if (!skill.findings.length) card.append(item("p", "", "검사에서 나온 것이 없습니다. 안전하다는 뜻은 아닙니다."));
    const files = item("details");
    const list = item("ul", "files");
    for (const name of skill.files) list.append(item("li", "", name));
    files.append(item("summary", "", "파일 " + skill.files.length + "개"), item("p", "muted", "열어 볼 곳: " + skill.folder), list);
    card.append(files);
    const hosts = HOSTS.map(([value, text]) => check(text + "에 설치", value));
    const places = item("div", "row");
    places.append(...hosts.map((one) => one.whole));
    const yes = button("승인하고 설치", async () => {
      if (!boxes.every((box) => box.checked)) { say(reason("skill_exceptions_required")); return; }
      yes.disabled = no.disabled = true;
      const result = await call("POST", base(project) + "/skills-answer", { id: skill.id, answer: "approve", token: skill.token,
        hosts: hosts.filter((one) => one.box.checked).map((one) => one.box.value), exceptions: boxes.map((box) => box.value) });
      yes.disabled = no.disabled = false;
      if (!result.ok) { failed(result); return; }
      await load();
      say(skill.name + " 스킬을 승인하고 설치했습니다.");
    });
    row.append(yes, no);
    card.append(places, row);
    return card;
  }

  // One line for each skill, and one box for each kind of refused finding: copies and large sets are common.
  function unknownList() {
    const open = rows.filter((row) => row.state === "unknown" || row.state === "changed" || row.state === "unreadable");
    $("skills-unknown").hidden = open.length === 0;
    $("skills-unknown-title").textContent = "승인하지 않은 스킬 " + open.length + "개";
    const picks = [];
    const rules = new Map();
    $("skills-unknown-list").replaceChildren(...open.map((row) => {
      const node = item("li");
      const one = check(row.name + " (" + STATES[row.state] + ")", row.id || "");
      one.box.checked = false;
      one.box.disabled = !row.id;
      if (row.id) picks.push([one.box, row]);
      node.append(one.whole);
      const more = item("details");
      const list = item("ul", "files");
      for (const place of row.places) list.append(item("li", "", place));
      for (const found of row.findings) {
        list.append(item("li", found.refused ? "readonly" : "", line(found)));
        if (found.refused) rules.set(found.rule, (rules.get(found.rule) || 0) + 1);
      }
      more.append(item("summary", "", "위치 " + row.places.length + "곳, 막은 항목 " + row.findings.filter((found) => found.refused).length + "개, 확인할 항목 " + row.findings.filter((found) => !found.refused).length + "개"), list);
      node.append(more);
      return node;
    }));
    const all = check("모두 고르기", "");
    all.box.addEventListener("change", () => { for (const [box] of picks) box.checked = all.box.checked; });
    const accepted = [...rules].map(([rule, number]) => check(label(rule) + " " + number + "개를 확인했고 예외로 승인합니다", rule));
    $("skills-unknown-rules").replaceChildren(...[all, ...accepted].map((one) => { const row = item("div"); row.append(one.whole); return row; }));
    $("skills-register").onclick = async () => {
      const skills = Object.fromEntries(picks.filter(([box]) => box.checked).map(([, row]) => [row.id, row.token]));
      if (!Object.keys(skills).length) { say(reason("skill_choice_required")); return; }
      const result = await call("POST", base(project) + "/skills-register", { skills, rules: accepted.filter((one) => one.box.checked).map((one) => one.box.value) });
      if (!result.ok) { failed(result); return; }
      await load();
      say("스킬 " + result.data.approved.length + "개를 승인했습니다.");
    };
  }

  function clear() {
    rows = [];
    for (const id of ["skills-waiting", "skills-unknown-list", "skills-unknown-rules", "skills-approved"]) $(id).replaceChildren();
    $("skills-unknown").hidden = true;
  }

  async function load() {
    project = lounge.current();
    clear();
    $("skills-title").textContent = project ? project.name + " 스킬" : "스킬";
    if (!project) { say("먼저 프로젝트를 고르세요."); return; }
    say("스킬을 확인하는 중입니다… 처음 열 때는 승인하지 않은 스킬을 모두 검사하느라 시간이 걸릴 수 있습니다.");
    const result = await call("GET", base(project) + "/skills");
    if (lounge.stopped()) return;
    if (!result.ok) { failed(result); return; }
    rows = result.data.skills;
    say(result.data.by ? "" : "승인하려면 먼저 보고함에서 답을 기록할 이름을 저장하세요.");
    $("skills-waiting").replaceChildren(...result.data.waiting.map(waitingCard));
    unknownList();
    const known = rows.filter((row) => row.state === "approved" || row.state === "baton");
    $("skills-approved").replaceChildren(...known.map((row) => item("li", "", row.name + ", " + STATES[row.state] + (row.approval ? ", " + row.approval.source + ", " + row.approval.by : ""))));
    $("skills-empty").hidden = known.length > 0;
  }

  lounge.opened.skills = load;
  $("skills-refresh").addEventListener("click", load);
  $("skills-fetch").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!project) { say("먼저 프로젝트를 고르세요."); return; }
    const source = $("skills-source").value.trim();
    const local = /^(?:[A-Za-z]:|[\\/~])/.test(source);
    say("스킬을 받는 중입니다…");
    const result = await call("POST", base(project) + "/skills-fetch", local ? { folder: source }
      : { source, path: $("skills-path").value.trim(), commit: $("skills-commit").value.trim() });
    if (!result.ok) { failed(result); return; }
    await load();
    say("받았습니다. 아래에서 내용을 확인하고 정하세요.");
  });
  lounge.onStop(clear);
})();
