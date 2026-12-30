"use strict";

const fixtureNames = {
  "missing-dependency": "Missing dependency",
  "failing-test": "Failing unit test",
  "lint-failure": "Ruff lint failure",
  "incomplete-log": "Incomplete log",
  "npm-lock-mismatch": "npm lockfile mismatch",
  "python-version-mismatch": "Python version mismatch",
  "generic-exit": "Generic exit code",
  "ambiguous-matrix-summary": "Ambiguous matrix run",
  "missing-artifact": "Missing artifact",
};

const caseList = document.querySelector("#case-list");
const sources = document.querySelector("#source-select");
const sourceLines = document.querySelector("#source-lines");
const sourcePicker = document.querySelector("#source-picker");
const citations = document.querySelector("#citations");
const traceList = document.querySelector("#trace-list");
const tabs = [...document.querySelectorAll('[role="tab"]')];
const cases = window.CI_TRIAGE_FIXTURES || [];
const navLinks = document.querySelectorAll(".site-nav a");

let activeCase;

function updateNav() {
  for (const link of navLinks) {
    if (link.hash === window.location.hash) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}

window.addEventListener("hashchange", updateNav);
updateNav();

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function activateTab(tab, moveFocus = false) {
  for (const candidate of tabs) {
    const active = candidate === tab;
    candidate.setAttribute("aria-selected", String(active));
    candidate.tabIndex = active ? 0 : -1;
    document.getElementById(candidate.getAttribute("aria-controls")).hidden = !active;
  }
  sourcePicker.hidden = tab.id !== "source-tab";
  if (moveFocus) tab.focus();
}

function renderSource(targetLine) {
  sourceLines.replaceChildren();
  const source = sources.value;
  const citationLines = new Set(activeCase.report.evidence
    .filter(cite => cite.source === source)
    .map(cite => cite.line));
  const lines = activeCase.sources[source] || {};
  let target;
  for (const [index, text] of Object.entries(lines)) {
    const line = Number(index);
    const row = element("li", "source-line");
    row.append(element("span", "source-line-number", index), element("code", "", text));
    if (citationLines.has(line)) row.classList.add("is-cited");
    if (line === targetLine) {
      row.classList.add("is-target");
      row.tabIndex = -1;
      target = row;
    }
    sourceLines.append(row);
  }
  if (target) {
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
}

function showCitation(cite) {
  activateTab(tabs[0]);
  sources.value = cite.source;
  renderSource(cite.line);
}

function renderCase(fixture) {
  activeCase = fixture;
  const { report, run } = fixture;
  const step = report.failed_step;
  for (const button of caseList.children) {
    button.setAttribute("aria-pressed", String(button.dataset.case === fixture.id));
  }
  document.querySelector("#case-title").textContent = step.name;
  document.querySelector("#case-meta").textContent =
    `Run #${run.id} · ${run.workflow} · ${step.job} / step ${step.number}`;
  document.querySelector("#case-diagnosis").textContent = report.diagnosis;
  document.querySelector("#case-action").textContent = report.next_action;
  const status = document.querySelector("#case-status");
  status.textContent = report.status === "diagnosed" ? "Diagnosed" : "Uncertain";
  status.dataset.status = report.status;
  citations.replaceChildren();
  for (const cite of report.evidence) {
    const button = element("button", "citation", `${cite.source}:${cite.line}`);
    button.type = "button";
    button.addEventListener("click", () => showCitation(cite));
    citations.append(button);
  }
  sources.replaceChildren();
  for (const source of Object.keys(fixture.sources)) {
    const name = source.startsWith("log:") ? `Step log · ${source.slice(4)}` : source.slice(5);
    sources.add(new Option(name, source));
  }
  traceList.replaceChildren();
  report.trace.forEach((entry, index) => {
    const row = element("li");
    const content = element("div");
    content.append(
      element("code", "", `${entry.tool} ${JSON.stringify(entry.arguments)}`),
      element("span", "trace-response", `→ ${entry.result}`),
    );
    row.append(element("span", "trace-index", String(index + 1)), content);
    traceList.append(row);
  });
  activateTab(tabs[0]);
  renderSource();
}

for (const fixture of cases) {
  const button = element("button", "case-button");
  button.type = "button";
  button.dataset.case = fixture.id;
  button.append(
    element("span", "case-number", `#${fixture.run.id}`),
    element("span", "", fixtureNames[fixture.id] || fixture.id),
  );
  button.addEventListener("click", () => renderCase(fixture));
  caseList.append(button);
}

if (cases.length) {
  renderCase(cases[0]);
  sources.addEventListener("change", () => renderSource());
} else {
  document.querySelector("#case-title").textContent = "Fixture reports unavailable";
  document.querySelector("#case-diagnosis").textContent = "Open the complete docs folder or regenerate the website fixture data.";
}

for (const [index, tab] of tabs.entries()) {
  tab.addEventListener("click", () => activateTab(tab));
  tab.addEventListener("keydown", event => {
    const directions = { ArrowRight: 1, ArrowLeft: -1 };
    let nextIndex;
    if (event.key in directions) {
      nextIndex = (index + directions[event.key] + tabs.length) % tabs.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = tabs.length - 1;
    } else {
      return;
    }
    event.preventDefault();
    activateTab(tabs[nextIndex], true);
  });
}

for (const button of document.querySelectorAll("[data-copy]")) {
  let reset;
  button.addEventListener("click", async () => {
    const command = document.getElementById(button.dataset.copy);
    const feedback = document.querySelector("#copy-status");
    window.clearTimeout(reset);
    try {
      await navigator.clipboard.writeText(command.textContent);
      button.textContent = "Copied";
      feedback.textContent = "Command copied to the clipboard.";
    } catch {
      const range = document.createRange();
      const selection = window.getSelection();
      range.selectNodeContents(command);
      selection.removeAllRanges();
      selection.addRange(range);
      button.textContent = "Selected";
      feedback.textContent = "Command selected. Use your copy shortcut.";
    }
    reset = window.setTimeout(() => { button.textContent = "Copy"; }, 2000);
  });
}
