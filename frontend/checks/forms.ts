// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

// The rule of the web app's forms against the cases that the Python test reads too. Run it with
// `yarn check:forms`; campit/cmp_camp/test_questions.py runs it as well.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { getMissing, getShown, type Answers, type Question } from "../src/forms/rule.ts";

interface Case {
	name: string;
	answers: Answers;
	shown: string[];
	missing: string[];
}

const file = new URL("../src/forms/cases.json", import.meta.url);
const { questions, cases }: { questions: Question[]; cases: Case[] } = JSON.parse(readFileSync(file, "utf8"));

for (const { name, answers, shown, missing } of cases) {
	const asked = getShown(questions, answers).map((question) => question.fieldname);
	assert.deepEqual(asked, shown, name);
	assert.deepEqual(getMissing(questions, answers), missing, name);
}
console.log(`${cases.length} cases pass`);
