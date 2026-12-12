import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { parseHTML } from "linkedom";
const raw = readFileSync("traces/airline.html", "utf8");
const { document, window } = parseHTML(raw);
const script = document.querySelectorAll("script");
assert.equal(script.length, 2);
const log = JSON.parse(readFileSync("traces/airline.json", "utf8"));
assert.deepEqual(JSON.parse(script[0].textContent), log);
const page = (id) => document.getElementById(id);
const location = { hash: "" };
page("source").showModal = () => page("source").setAttribute("open", "");
page("source").close = () => page("source").removeAttribute("open");
const ctx = vm.createContext({ document, window, location });
vm.runInContext(script[1].textContent, ctx, { timeout: 15000 });
const show = (key) => {
  location.hash = "#" + key;
  window.dispatchEvent(new window.Event("hashchange"));
};
assert.equal(page("headline").textContent, "Fare restriction stands");
assert.equal(document.querySelector("mark").textContent, "evacuation");
assert.equal(document.querySelector("del").textContent, "illness");
assert.equal(document.querySelectorAll("nav button").length, 7);
for (const step of log.steps) {
  document.querySelector('button[data-case="' + step.case + '"]').click();
  assert.equal(location.hash, step.case);
  show(step.case);
  assert.equal(page("headline").textContent, step.reading);
  assert.equal(document.querySelectorAll("details").length, step.passage_count);
  assert.equal(
    document.querySelector("button[aria-current=true]").dataset.case,
    step.case,
  );
  for (const [i, button] of [
    ...document.querySelectorAll(".extract button"),
  ].entries()) {
    button.click();
    assert.ok(page("source").hasAttribute("open"));
    assert.equal(
      page("sourceText").querySelector("mark").textContent,
      step.passages[i].text,
    );
    assert.ok(
      page("digest").textContent.includes(step.passages[i].source_sha256),
    );
    page("close").click();
    assert.ok(!page("source").hasAttribute("open"));
  }
  document.querySelector('button[data-pane="1"]').click();
  assert.equal(
    document.querySelectorAll("#detail .plain").length,
    step.links.length,
  );
  document.querySelector('button[data-pane="2"]').click();
  assert.equal(
    document.querySelectorAll("#detail .plain").length,
    Object.keys(step.binding).length + 1,
  );
  assert.ok(page("detail").textContent.includes(step.receipt));
  document.querySelector('button[data-pane="0"]').click();
  if (step.case === "tiny")
    assert.match(page("detail").textContent, /No sendable request/);
  if (step.case === "unknown")
    assert.match(page("detail").textContent, /Possible/);
  console.log(step.case, step.passage_count, step.links.length, "ok");
}
show("amended");
page("swap").click();
assert.equal(location.hash, "covered");
show("covered");
page("swap").click();
assert.equal(location.hash, "amended");
show("constructor");
assert.equal(page("headline").textContent, "Fare restriction stands");
console.log("all interactive cases passed");
