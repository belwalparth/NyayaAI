import assert from "node:assert/strict";
import test from "node:test";
import { FAQ_SOURCES, GENERAL_LOADING_TIPS, LIFE_SECTIONS, sectionFor } from "../lib/life-sections";

test("six life sections each provide six complete, uniquely addressable instant answers", () => {
  assert.equal(LIFE_SECTIONS.length, 6);
  const questions = LIFE_SECTIONS.flatMap((section) => section.questions);
  assert.equal(questions.length, 36);
  assert.equal(new Set(questions.map((question) => question.id)).size, 36);
  for (const section of LIFE_SECTIONS) {
    assert.equal(section.questions.length, 6);
    assert.ok(section.scope.trim());
    for (const question of section.questions) {
      assert.ok(question.question.trim());
      assert.ok(question.answer.length && question.answer.every((paragraph) => paragraph.trim().length > 30));
      assert.ok(question.sources.length);
      assert.ok(question.sources.every((source) => FAQ_SOURCES[source]));
    }
  }
});

test("source links use official domains and do not reintroduce the excluded Registration snapshot", () => {
  for (const source of Object.values(FAQ_SOURCES)) {
    const url = new URL(source.url);
    assert.equal(url.protocol, "https:");
    assert.ok(url.hostname.endsWith(".gov.in") || url.hostname.endsWith(".nic.in") || ["cert-in.org.in", "www.rbi.org.in"].includes(url.hostname));
    assert.ok(source.scope);
    assert.equal(url.href.includes("68fce2b6-753d-4b78-8552-27a40a4336fe"), false);
  }
  assert.match(FAQ_SOURCES.tenancy.scope, /not a uniform nationwide/);
  assert.match(sectionFor("rental")!.scope, /not a rule that automatically applies everywhere/);
});

test("loading facts retain prepared wording, qualifications and sources", () => {
  assert.equal(sectionFor("basic_rights")?.id, "criminal");
  assert.equal(sectionFor("auto"), undefined);
  const questions = new Set(LIFE_SECTIONS.flatMap((section) => section.questions));
  assert.ok(GENERAL_LOADING_TIPS.length >= 2);
  for (const fact of GENERAL_LOADING_TIPS) assert.ok(questions.has(fact));
});
