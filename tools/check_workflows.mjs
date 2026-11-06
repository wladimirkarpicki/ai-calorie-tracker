/* Валидация GitHub workflows: парсинг YAML + проверка jobs. */

import yaml from "js-yaml";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const workflowsDir = path.resolve(here, "..", ".github", "workflows");

let failed = false;

for (const file of fs.readdirSync(workflowsDir).filter((f) => f.endsWith(".yml"))) {
  try {
    const doc = yaml.load(fs.readFileSync(path.join(workflowsDir, file), "utf8"));
    const jobs = Object.keys(doc.jobs || {});
    if (jobs.length === 0) {
      console.log(`EMPTY JOBS: ${file}`);
      failed = true;
      continue;
    }
    for (const [name, job] of Object.entries(doc.jobs)) {
      if (!job.steps || job.steps.length === 0) {
        console.log(`NO STEPS: ${file} -> ${name}`);
        failed = true;
      }
    }
    console.log(`OK ${file}: jobs=${jobs.join(",")}`);
  } catch (err) {
    console.log(`YAML FAIL ${file}: ${err.message}`);
    failed = true;
  }
}

process.exit(failed ? 1 : 0);
