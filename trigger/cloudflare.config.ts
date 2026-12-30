import { defineConfig, triggers } from "cf/config";

export default defineConfig({
  worker: {
    name: "airpor-ir-poll-trigger",
    compatibilityDate: "2026-12-01",
    entrypoint: "src/index.js",
    workersDev: false,
    observability: { enabled: true },
    // One minute after ika-poll-trigger, which starts the readings of ika-archive.
    triggers: [triggers.scheduled({ schedule: "1-59/10 * * * *" })],
  },
});
