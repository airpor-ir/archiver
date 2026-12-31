// When the Worker starts which workflow. Times are UTC; Tehran is 3:30 ahead.
import airports from "../../airports.json" with { type: "json" };

const MONDAY = 1;

/** The workflows to start in the minute of `date`: [{ repo, workflow, inputs }]. `more` has the lists of the secrets. */
export function due(date, more = {}) {
  const minute = date.getUTCMinutes();
  const now = date.getUTCHours() * 60 + minute;
  const at = (hour, min = 0) => now === hour * 60 + min;
  const monday = date.getUTCDay() === MONDAY;
  const jobs = [];
  const start = (repo, workflow, inputs) => jobs.push({ repo, workflow, inputs });

  // The archives take turns, a minute or more apart, so that they do not all start at once.
  airports.forEach(({ repo }, position) => {
    if (minute % 10 === 1) start(repo, "poll.yml");
    if (at(20, 40 + position)) start(repo, "daily.yml"); // 00:10 to 00:47 in Tehran
    if (at(7, 2 * position) || at(13, 2 * position)) start(repo, "aircraft.yml"); // after gather.yml
    if (monday && at(0, 5 * position)) start(repo, "backup.yml", { target: "software-heritage" });
    if (date.getUTCDate() === 2 && at(4, 5 * position)) start(repo, "backup.yml", { target: "zenodo" });
  });

  if (at(4, 40) || at(10, 40)) start("archiver", "gather.yml"); // adsb.lol publishes a day around 03:30
  if (at(23, 30)) start("archiver", "dataset.yml", { kaggle: String(monday) }); // 03:00 in Tehran, after the daily builds
  if (monday && at(6, 20)) start("archiver", "backup-all.yml");
  if (minute === 27) start("archiver", "watch.yml");

  const startListed = (list = "") => list.split(/\s+/).filter(Boolean).forEach((entry) => start(...entry.split("/")));
  if (minute === 1) startListed(more.HOURLY);
  if (date.getUTCDate() === 2 && at(1, 30)) startListed(more.MONTHLY);
  return jobs;
}
