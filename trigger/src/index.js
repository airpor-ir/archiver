// Starts the poll.yml of every archive every 10 minutes, since GitHub's own schedule only starts a few runs a day.
// GITHUB_TOKEN is a fine-grained token of the airpor-ir organization with "Actions: Read and write".
// HOURLY is optional: other workflows of the organization to start once an hour, at one minute past, as
// "repository/workflow.yml" separated by spaces. It is a secret because such a repository may be private.
import airports from "../../airports.json";

async function start(repo, token, workflow = "poll.yml") {
  const response = await fetch(
    `https://api.github.com/repos/airpor-ir/${repo}/actions/workflows/${workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "airpor-ir-poll-trigger",
      },
      body: JSON.stringify({ ref: "main" }),
    },
  );
  if (!response.ok) throw new Error(`${repo} ${workflow}: HTTP ${response.status} ${await response.text()}`);
  // A body that is not read keeps its connection, and a Worker has only a few.
  await response.body?.cancel();
}

export default {
  async scheduled(controller, env) {
    if (!env.GITHUB_TOKEN) throw new Error("the GITHUB_TOKEN secret is not set");
    const jobs = airports.map(({ repo }) => [repo, "poll.yml"]);
    if (new Date(controller.scheduledTime).getUTCMinutes() < 10) {
      for (const entry of (env.HOURLY ?? "").split(/\s+/).filter(Boolean)) jobs.push(entry.split("/"));
    }
    // The free plan allows 50 requests for each run of a Worker.
    const results = await Promise.allSettled(jobs.map(([repo, workflow]) => start(repo, env.GITHUB_TOKEN, workflow)));
    const failed = results.filter(({ status }) => status === "rejected").map(({ reason }) => reason.message);
    console.log(`started ${results.length - failed.length} of ${results.length}`);
    // Failing the run is what shows it in Cloudflare.
    if (failed.length) throw new Error(failed.join("\n"));
  },
};
