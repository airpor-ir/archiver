// Starts the workflows of the airpor-ir organization at the times of timetable.js, since GitHub's own schedule starts
// many of them hours late or not at all. It runs every minute.
// GITHUB_TOKEN is a fine-grained token of the organization with "Actions: Read and write".
// HOURLY and MONTHLY are optional: more workflows to start at one minute past every hour, and on the 2nd of every month
// at 01:30, as "repository/workflow.yml" separated by spaces. They are secrets because such a repository may be private.
import { due } from "./timetable.js";

const REQUESTS = 50; // for each run of a Worker on the free plan

async function start({ repo, workflow, inputs }, token) {
  const response = await fetch(
    `https://api.github.com/repos/airpor-ir/${repo}/actions/workflows/${workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "airpor-ir-poll-trigger",
      },
      body: JSON.stringify({ ref: "main", inputs }),
    },
  );
  if (!response.ok) throw new Error(`${repo} ${workflow}: HTTP ${response.status} ${await response.text()}`);
  // A body that is not read keeps its connection, and a Worker has only a few.
  await response.body?.cancel();
}

/** Starts the jobs. Returns those that failed, with their errors. */
async function startAll(jobs, token) {
  const results = await Promise.allSettled(jobs.map((job) => start(job, token)));
  return jobs.flatMap((job, index) => (results[index].status === "rejected" ? [{ job, error: results[index].reason }] : []));
}

export default {
  async scheduled(controller, env) {
    const jobs = due(new Date(controller.scheduledTime), env);
    if (!jobs.length) return;
    if (!env.GITHUB_TOKEN) throw new Error("the GITHUB_TOKEN secret is not set");
    let failed = await startAll(jobs, env.GITHUB_TOKEN);
    // A job that is due once a day or a week gets a second chance.
    const again = failed.slice(0, REQUESTS - jobs.length);
    if (again.length) failed = [...(await startAll(again.map(({ job }) => job), env.GITHUB_TOKEN)), ...failed.slice(again.length)];
    console.log(`started ${jobs.length - failed.length} of ${jobs.length}`);
    // Failing the run is what shows it in Cloudflare.
    if (failed.length) throw new Error(failed.map(({ error }) => error.message).join("\n"));
  },
};
