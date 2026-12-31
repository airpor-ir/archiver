import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { due } from "./src/timetable.js";
import worker from "./src/index.js";

const airports = JSON.parse(readFileSync(new URL("../airports.json", import.meta.url)));
const HOUR = 3600e3;

/** Every job of the days from `first`, as { time, repo, workflow, inputs }. */
function run(first, days, more) {
  const jobs = [];
  for (let time = Date.parse(first); time < Date.parse(first) + days * 24 * HOUR; time += 60e3) {
    const found = due(new Date(time), more);
    assert.ok(found.length <= 45, `${found.length} requests at ${new Date(time).toISOString()}`);
    jobs.push(...found.map((job) => ({ time: new Date(time).toISOString().slice(0, 16), ...job })));
  }
  return jobs;
}

// Monday, 2027-02-01 to Sunday, 2027-02-28: the 2nd of the month is in it.
const month = run("2027-02-01T00:00Z", 28, { HOURLY: "private/ledger.yml", MONTHLY: "private/research.yml private/more.yml" });
const of = (repo, workflow) => month.filter((job) => job.repo === repo && job.workflow === workflow);

test("every archive gets all of its jobs", () => {
  for (const { repo } of airports) {
    assert.equal(of(repo, "poll.yml").length, 28 * 24 * 6, repo);
    assert.equal(of(repo, "daily.yml").length, 28, repo);
    assert.equal(of(repo, "aircraft.yml").length, 2 * 28, repo);
    const targets = of(repo, "backup.yml").map((job) => job.inputs.target);
    assert.deepEqual(targets.sort(), [...Array(4).fill("software-heritage"), "zenodo"], repo);
  }
});

test("the shared jobs", () => {
  assert.deepEqual(of("archiver", "gather.yml").slice(0, 2).map((job) => job.time), ["2027-02-01T04:40", "2027-02-01T10:40"]);
  assert.equal(of("archiver", "watch.yml").length, 28 * 24);
  assert.deepEqual(
    of("archiver", "backup-all.yml").map((job) => job.time),
    ["2027-02-01T06:20", "2027-02-08T06:20", "2027-02-15T06:20", "2027-02-22T06:20"],
  );
  const dataset = of("archiver", "dataset.yml");
  assert.equal(dataset.length, 28);
  assert.deepEqual(dataset.filter((job) => job.inputs.kaggle === "true").map((job) => job.time.slice(8, 10)), ["01", "08", "15", "22"]);
});

test("every workflow it starts exists and takes its inputs", () => {
  const root = new URL("../", import.meta.url);
  for (const { repo, workflow, inputs } of month.filter((job) => job.repo !== "private")) {
    const folder = repo === "archiver" ? "" : "templates/";
    const text = readFileSync(new URL(`${folder}.github/workflows/${workflow}`, root), "utf8");
    assert.match(text, /^  workflow_dispatch:/m, workflow);
    for (const name of Object.keys(inputs ?? {})) assert.match(text, new RegExp(`^      ${name}:`, "m"), `${workflow} ${name}`);
  }
});

test("the aircraft follow gather.yml and the dataset follows the daily builds", () => {
  const day = month.filter((job) => job.time.startsWith("2027-02-03"));
  const times = (workflow) => day.filter((job) => job.workflow === workflow).map((job) => job.time.slice(11)).sort();
  assert.ok(times("gather.yml")[0] < times("aircraft.yml")[0]);
  assert.ok(times("daily.yml").at(-1) < times("dataset.yml")[0]);
});

test("the workflows of HOURLY and MONTHLY", () => {
  assert.equal(of("private", "ledger.yml").length, 28 * 24);
  for (const name of ["research.yml", "more.yml"]) assert.deepEqual(of("private", name).map((job) => job.time), ["2027-02-02T01:30"]);
  assert.equal(due(new Date("2027-02-03T12:01Z")).length, airports.length);
});

function mock(t, answer) {
  const asked = [];
  t.mock.method(globalThis, "fetch", async (url, { body }) => {
    asked.push({ url, body: JSON.parse(body) });
    return answer(url, asked.length);
  });
  t.mock.method(console, "log", () => {});
  return asked;
}
const at = (time) => worker.scheduled({ scheduledTime: Date.parse(time) }, { GITHUB_TOKEN: "t" });

test("a job is started with its inputs, and nothing in a minute without jobs", async (t) => {
  const asked = mock(t, () => new Response(null, { status: 204 }));
  await at("2027-02-03T03:02Z");
  assert.equal(asked.length, 0);
  await at("2027-02-01T23:30Z");
  assert.deepEqual(asked, [
    {
      url: "https://api.github.com/repos/airpor-ir/archiver/actions/workflows/dataset.yml/dispatches",
      body: { ref: "main", inputs: { kaggle: "true" } },
    },
  ]);
});

test("a failed start is tried once more, and never beyond 50 requests", async (t) => {
  const asked = mock(t, (url, count) => new Response(null, { status: count === 1 ? 502 : 204 }));
  await at("2027-02-01T06:20Z");
  assert.equal(asked.length, 2);
  t.mock.restoreAll();
  const all = mock(t, () => new Response("no", { status: 500 }));
  await assert.rejects(at("2027-02-03T03:01Z"), /thr-archive poll\.yml: HTTP 500/);
  assert.equal(all.length, 50);
});
