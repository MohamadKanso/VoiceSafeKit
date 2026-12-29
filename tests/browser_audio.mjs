import test from "node:test";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { alignWords, audioSpans, maskedWave, MAX_SECONDS, RATE } from "../docs/audio.mjs";

const text = "PIN is 4821. Thanks!";
const chunks = [
  { text: " PIN", timestamp: [0, 0.1] },
  { text: " is", timestamp: [0.1, 0.35] },
  { text: " 4821.", timestamp: [0.35, 0.6] },
  { text: " Thanks!", timestamp: [0.6, 1.22] },
];

test("partial word masks cover the entire timed word, plus padding", () => {
  const words = alignWords(text, chunks, 1);
  assert.equal(words.at(-1).to, 1);
  assert.deepEqual(audioSpans(words, [{ start: 8, end: 9 }], 1, 0.1),
    [{ from: 0.35 - 0.1, to: 0.7 }]);
  const all = [{ start: 1, end: 5 }, { start: 7, end: 10 }, { start: 12, end: 15 }];
  assert.deepEqual(audioSpans(words, all, 1), [{ from: 0, to: 1 }]);
});

test("incomplete timing or unmatched transcript disables the download", () => {
  assert.equal(alignWords(text, chunks.slice(1), 1), null);
  assert.equal(alignWords(text, chunks.slice(0, 2), 1), null);
  assert.equal(alignWords(text, chunks.filter((_, i) => i !== 1), 1), null);
  assert.equal(alignWords(text.replace("4821", "0000"), chunks, 1), null);
  assert.equal(alignWords("hello", [{text: "hello", timestamp: [null, 1]}], 1), null);
  assert.equal(audioSpans(alignWords(text, chunks, 1), [{start: 100, end: 120}], 1), null);
  assert.throws(() => maskedWave(new Float32Array(RATE), [], false));
});

test("a final word with no end time is masked through the end of the file", () => {
  const words = alignWords("4821", [{text: "4821", timestamp: [0, null]}], 1);
  assert.deepEqual(audioSpans(words, [{start: 1, end: 3}], 1), [{from: 0, to: 1}]);
});

test("neither mode mixes the original samples into a masked span", async () => {
  const samples = new Float32Array(RATE).fill(0.75);
  for (const silent of [false, true]) {
    const masks = [{ from: 0.25, to: 0.75 }];
    const wave = maskedWave(samples, masks, silent);
    const inverted = maskedWave(samples.map(x => -x), masks, silent);
    const pcm = new DataView(await wave.arrayBuffer());
    const reference = new DataView(await inverted.arrayBuffer());
    assert.equal(wave.size, 44 + RATE * 2);
    assert.equal(pcm.getUint32(24, true), RATE);
    assert.equal(pcm.getUint16(34, true), 16);
    let audible = false;
    for (let i = 0; i < RATE; i++) {
      const value = pcm.getInt16(44 + i * 2, true);
      if (i < RATE / 4 || i >= 3 * RATE / 4) {
        assert.equal(value, Math.round(0.75 * 32767));
      } else {
        assert.equal(value, reference.getInt16(44 + i * 2, true));
        if (value) audible = true;
      }
    }
    assert.equal(audible, !silent);
  }
});

test("two-minute recording with 1,000 masks retains sample count", () => {
  const samples = new Float32Array(RATE * MAX_SECONDS);
  const spans = Array.from({length: 1000}, (_, i) => ({from: i / 10, to: i / 10 + 0.08}));
  assert.equal(maskedWave(samples, spans, false).size, 44 + 2 * samples.length);
});

test("the pre-transcribed demo masks both name and phone in the shipped WAV", () => {
  const read = path => readFileSync(new URL("../docs/" + path, import.meta.url));
  const sample = JSON.parse(read("assets/sample-call.json").toString());
  const wav = read("assets/sample-call.wav");
  assert.equal(wav.readUInt16LE(22), 1);
  assert.equal(wav.readUInt32LE(24), RATE);
  assert.equal(wav.readUInt16LE(34), 16);
  const duration = wav.readUInt32LE(wav.indexOf("data") + 4) / (RATE * 2);
  const text = sample.text.trim();
  const app = read("app.js").toString();
  const core = app.slice(app.indexOf("// ---- VSK analysis core"), app.indexOf("// ---- end VSK"));
  const analyze = new Function(core + "\nreturn analyzeTranscript;")();
  const { findings, safeTranscript } = analyze(text);
  assert.equal(safeTranscript, "This is [name removed], my mobile number is [phone removed], thank you.");
  const spans = audioSpans(alignWords(text, sample.chunks, duration), findings, duration);
  assert.equal(spans.length, 2);
  assert.ok(spans[0].from <= 0.6 && spans[0].to >= 1.8);
  assert.ok(spans[1].from <= 3.02 && spans[1].to >= 8 && spans[1].to < duration);
});
