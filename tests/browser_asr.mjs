// Offline regression from a fictional, noisy Whisper result through the browser's WAV export.
// The samples are synthetic test signals. No recording, model or network is required.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { RATE, alignWords, audioSpans, maskedWave } from "../docs/audio.mjs";

const app = readFileSync(new URL("../docs/app.js", import.meta.url), "utf8");
const core = app.slice(app.indexOf("// ---- VSK analysis core"), app.indexOf("// ---- end VSK"));
const analyze = new Function(core + "\nreturn analyzeTranscript;")();

// The recognizer mistranscribed the card cue, split the seven digits, and lost
// the @. The domain suffix has its own timestamp but no preceding space.
const chunks = [
  [" Okay,", 0, 0.25], [" my", 0.25, 0.5], [" name", 0.5, 0.75], [" is", 0.75, 1],
  [" Tovin.", 1, 1.5],
  [" I'm", 1.5, 1.75], [" a", 1.75, 2], [" card", 2, 2.25],
  [" number", 2.25, 2.75], [" is", 2.75, 3],
  [" 7654", 3, 3.75], [" 231.", 3.75, 4.5],
  [" My", 4.5, 4.75], [" email", 4.75, 5.25], [" is", 5.25, 5.5],
  [" vskfake582gm", 5.5, 6.5], [".com.", 6.5, 7],
  [" Thank", 7, 7.25], [" you.", 7.25, 7.5],
].map(([text, start, end]) => ({ text, timestamp: [start, end] }));
const duration = 7.5;
const text = chunks.map(chunk => chunk.text).join("").trim();
const { findings, safeTranscript } = analyze(text);

test("a partial card and a fused address keep their original transcript offsets", () => {
  assert.deepEqual(findings.map(f => [f.kind, text.slice(f.start, f.end)]), [
    ["person_name", "Tovin"],
    ["payment_card_partial", "7654 231"],
    ["email", "vskfake582gm.com"],
  ]);
  assert.equal(safeTranscript,
    "Okay, my name is [name removed]. I'm a card number is [partial card reference removed]. " +
    "My email is [email removed]. Thank you.");
});

test("unrelated counts and public websites stay audible without a private cue", () => {
  const ordinary = "We counted 7654231 items. Visit example.com for details.";
  const result = analyze(ordinary);
  const words = alignWords(ordinary, [{ text: ordinary, timestamp: [0, 3] }], 3);
  assert.equal(result.safeTranscript, ordinary);
  assert.deepEqual(audioSpans(words, result.findings, 3), []);
});

test("a missing address suffix in the word timings blocks audio export", () => {
  const incomplete = chunks.filter(chunk => chunk.text !== ".com.");
  const words = alignWords(text, incomplete, duration);
  assert.equal(words, null);
  assert.equal(audioSpans(words, findings, duration), null);
});

test("the WAV masks all three details, including split digits and the final .com", async () => {
  const words = alignWords(text, chunks, duration);
  const spans = audioSpans(words, findings, duration);
  // The card and email intervals touch after padding, with no exposed seam.
  const expected = [
    { from: 1 - 0.55, to: 1.5 + 0.45 },
    { from: 3 - 0.55, to: 7 + 0.45 },
  ];
  assert.deepEqual(spans, expected);

  const samples = Float32Array.from({ length: duration * RATE },
    (_, i) => i % 2 ? -0.625 : 0.75);
  const read = async silent => new DataView(await maskedWave(samples, spans, silent).arrayBuffer());
  const beep = await read(false);
  const silence = await read(true);
  const maskAt = new Uint8Array(samples.length);
  expected.forEach(({ from, to }, i) =>
    maskAt.fill(i + 1, Math.floor(from * RATE), Math.ceil(to * RATE)));
  const audible = new Set();
  for (let i = 0; i < samples.length; i++) {
    const tone = beep.getInt16(44 + 2 * i, true);
    const quiet = silence.getInt16(44 + 2 * i, true);
    if (maskAt[i]) {
      assert.equal(quiet, 0);
      assert.ok(Math.abs(tone) < 0.2 * 32767);
      if (tone) audible.add(maskAt[i]);
    } else {
      const original = Math.round(samples[i] * 32767);
      assert.equal(tone, original);
      assert.equal(quiet, original);
    }
  }
  assert.deepEqual([...audible], [1, 2]);
});

test("when the word card is missing the entire number and address are still covered", () => {
  const heard = chunks.filter(c => c.timestamp[0] >= 2.25);
  heard.unshift({ text: " Okay, my", timestamp: [0, 2.25] });
  const source = heard.map(c => c.text).join("").trim();
  const result = analyze(source);
  assert.equal(result.safeTranscript,
    "Okay, my number is [detail removed]. My email is [email removed]. Thank you.");
  const words = alignWords(source, heard, duration);
  assert.deepEqual(audioSpans(words, result.findings, duration),
    [{ from: 3 - 0.55, to: 7 + 0.45 }]);
  assert.equal(analyze("My phone number is 7654 231.").safeTranscript,
    "My phone number is [phone removed].");
  assert.equal(analyze("My car number is 7654 231.").safeTranscript,
    "My car number is [detail removed].");
  assert.deepEqual(analyze("My order number is 7654 231.").findings, []);
});

test("weak email cue needs a fused address and leaves standalone sites alone", () => {
  const mixed = "My number is 9476 205. My ammo is cedar73gml.com.";
  assert.equal(analyze(mixed).safeTranscript,
    "My number is [detail removed]. My ammo is [email removed].");
  for (const control of ["My mail is delayed.", "My website is cedar73gml.com."]) {
    assert.equal(analyze(control).safeTranscript, control);
  }
});

test("a brief spoken introduction masks just the first name", () => {
  const intro = "Hi, good morning. This is Éloïse.";
  const result = analyze(intro);
  assert.equal(result.safeTranscript, "Hi, good morning. This is [name removed].");
  const tokens = alignWords(intro, [
    {text: "Hi, good morning. This is", timestamp: [0, 2]},
    {text: " Éloïse.", timestamp: [2, 2.65]},
  ], 3);
  const spans = audioSpans(tokens, result.findings, 3);
  assert.equal(spans.length, 1);
  assert.deepEqual(spans[0], { from: 2 - 0.55, to: 3 });
  assert.equal(analyze("Hi, this is Support.").findings.length, 0);
});
