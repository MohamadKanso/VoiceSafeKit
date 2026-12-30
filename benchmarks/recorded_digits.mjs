// Run via recorded_digits.py --browser. Use the demo detector and WAV writer
// with the same human speech, transcript labels and offsets as the Python run.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { RATE, alignWords, audioSpans, maskedWave } from "../docs/audio.mjs";

const app = readFileSync(new URL("../docs/app.js", import.meta.url), "utf8");
const core = app.slice(app.indexOf("// ---- VSK analysis core"), app.indexOf("// ---- end VSK"));
const analyze = new Function(core + "\nreturn analyzeTranscript;")();
const { cues, offsets, rate } = JSON.parse(process.argv[2]);
assert.equal(rate, 8000);
assert.equal(RATE, 2 * rate);

// One second of guard audio at both edges. Double each FSDD sample to get
// the demo's 16 kHz sample rate without moving the boundaries.
function prepare(bytes) {
  const samples = new Float32Array(2 * RATE + bytes.length).fill(0.125);
  for (let i = 0; i < bytes.length; i += 2) {
    samples[RATE + i] = samples[RATE + i + 1] = bytes.readInt16LE(i) / 32768;
  }
  return samples;
}

// The default 880 Hz bleep completes 11 cycles per 200 frames. Its fade
// must end before the first digit and start again only after the last.
const tone = Int16Array.from({ length: 200 },
  (_, i) => Math.round(32767 * 0.15 * Math.sin(2 * Math.PI * 11 * i / 200)));

async function checkWave(samples, spans, silent) {
  const wav = new DataView(await maskedWave(samples, spans, silent).arrayBuffer());
  assert.equal(wav.byteLength, 44 + 2 * samples.length);
  assert.equal(wav.getUint32(24, true), RATE);
  const sample = i => wav.getInt16(44 + 2 * i, true);
  for (let i = 0; i < RATE / 4; i++) {
    assert.equal(sample(i), 4096);
    assert.equal(sample(samples.length - 1 - i), 4096);
  }
  const end = samples.length - RATE;
  const covering = spans.find(span => span.from <= 1 && span.to >= end / RATE);
  if (!covering) return false;
  const start = Math.floor(covering.from * RATE);
  for (let i = RATE; i < end; i++) {
    if (sample(i) !== (silent ? 0 : tone[(i - start) % tone.length])) return false;
  }
  return true;
}

const scores = new Map();
const lines = createInterface({ input: process.stdin, crlfDelay: Infinity });
for await (const line of lines) {
  const [digits, splitFrame, pcm] = JSON.parse(line);
  const samples = prepare(Buffer.from(pcm, "base64"));
  const duration = samples.length / RATE;
  const middle = 1 + splitFrame / rate;
  for (const cue of cues) {
    for (const [condition, [late, early]] of Object.entries(offsets)) {
      const name = cue.padEnd(19) + condition.padEnd(9);
      if (!scores.has(name)) scores.set(name, { total: 0, text: 0, silence: 0, beep: 0 });
      const score = scores.get(name);
      score.total++;
      const chunks = cue.split(" ").map((text, i) => ({ text, timestamp: [i / 5, (i + 1) / 5] }));
      chunks.push(
        { text: digits.slice(0, 4), timestamp: [1 + late, middle] },
        { text: digits.slice(4), timestamp: [middle, duration - 1 - early] },
      );
      const text = chunks.map(c => c.text).join(" ");
      const { findings, safeTranscript } = analyze(text);
      if (findings.length && !/\d/.test(safeTranscript)) score.text++;
      const words = alignWords(text, chunks, duration);
      const spans = audioSpans(words, findings, duration);
      if (!spans?.length) continue;
      if (await checkWave(samples, spans, true)) score.silence++;
      if (await checkWave(samples, spans, false)) score.beep++;
    }
  }
}

assert.equal(scores.size, cues.length * Object.keys(offsets).length);
for (const [name, score] of scores) {
  const { total, text, silence, beep } = score;
  console.log(name, "text", text + "/" + total, " silence", silence + "/" + total,
    " beep", beep + "/" + total);
  if ([text, silence, beep].some(count => count !== total)) process.exitCode = 1;
}
