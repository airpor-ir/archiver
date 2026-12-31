import { defineConfig, triggers } from "cf/config";

export default defineConfig({
  worker: {
    name: "airpor-ir-poll-trigger",
    compatibilityDate: "2026-12-01",
    entrypoint: "src/index.js",
    workersDev: false,
    observability: { enabled: true },
    // Every minute; src/timetable.js knows what is due. The free plan allows five schedules for each account.
    triggers: [triggers.scheduled({ schedule: "* * * * *" })],
  },
});
