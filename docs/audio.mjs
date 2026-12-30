// Whisper and the WAV export share a 16 kHz mono timeline. All indices are
// relative to the exact, unedited transcription returned by the model.
export const RATE = 16000;
export const MAX_SECONDS = 120;
// Match voicesafekit.audio. Leave extra room for the onset of the first digit.
const PREROLL = 0.55;
const POSTROLL = 0.45;

export function alignWords(text, chunks, duration) {
  if (!Number.isFinite(duration) || duration <= 0) return null;
  const words = [];
  let cursor = 0;
  for (const chunk of chunks || []) {
    const token = chunk.text?.trim();
    if (!token) continue;
    const [from, to] = chunk.timestamp || [];
    const start = text.indexOf(token, cursor);
    // A mismatched token, internal gap or bad timestamp must never produce
    // a download that silently skips a detection.
    if (start === -1 || text.slice(cursor, start).trim() ||
        !Number.isFinite(from) || from < 0 || from >= duration ||
        (words.length && from < words.at(-1).from) ||
        (to != null && (!Number.isFinite(to) || to < from))) return null;
    cursor = start + token.length;
    words.push({ start, end: cursor, from, to: Math.min(to ?? duration, duration) });
  }
  if (!words.length || text.slice(cursor).trim()) return null;
  for (let i = 0; i < words.length; i++) {
    // If a run collapses onto points, any of those words could have been
    // spoken anywhere in the gap. Include both neighbouring words in full.
    if (words[i].to !== words[i].from) continue;
    const first = i;
    while (i + 1 < words.length && words[i + 1].from === words[i + 1].to) i++;
    const from = words[first - 1]?.from ?? 0;
    const to = Math.max(words[first - 1]?.to ?? 0, words[i + 1]?.to ?? duration);
    if (to <= from) return null;
    for (let j = first; j <= i; j++) {
      words[j].from = from;
      words[j].to = to;
    }
  }
  return words;
}

export function audioSpans(words, masks, duration, padding) {
  if (!words || !Number.isFinite(duration) || duration <= 0) return null;
  if (padding != null && (!Number.isFinite(padding) || padding < 0)) return null;
  const spans = [];
  for (const mask of masks) {
    const hit = words.filter(word => mask.start < word.end && word.start < mask.end);
    if (!hit.length || hit.some(w => !Number.isFinite(w.from) || !Number.isFinite(w.to) ||
        w.from < 0 || w.from >= duration || w.to <= w.from)) return null;
    spans.push({
      from: Math.max(0, Math.min(...hit.map(w => w.from)) - (padding ?? PREROLL)),
      to: Math.min(duration, Math.max(...hit.map(w => w.to)) + (padding ?? POSTROLL)),
    });
  }
  return mergeSpans(spans);
}

function mergeSpans(spans) {
  const merged = [];
  for (const span of spans.sort((a, b) => a.from - b.from)) {
    const last = merged.at(-1);
    if (last && span.from <= last.to) last.to = Math.max(last.to, span.to);
    else merged.push(span);
  }
  return merged;
}

// Write a new PCM file. No source metadata, original channels or original
// samples inside a masked interval go into the file, including at fade edges.
export function maskedWave(samples, spans, silent) {
  if (!spans?.length) throw new Error("No timed redactions");
  const duration = samples.length / RATE;
  const intervals = mergeSpans(spans.map(({ from, to }) => {
    if (!Number.isFinite(from) || !Number.isFinite(to) ||
        from < 0 || from >= duration || to <= from) throw new Error("Invalid redaction timing");
    return { from: Math.floor(from * RATE), to: Math.min(samples.length, Math.ceil(to * RATE)) };
  }));
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const ascii = (offset, text) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  ascii(0, "RIFF");
  view.setUint32(4, buffer.byteLength - 8, true);
  ascii(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, RATE, true);
  view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  ascii(36, "data");
  view.setUint32(40, samples.length * 2, true);
  let active = 0;
  for (let i = 0; i < samples.length; i++) {
    while (active < intervals.length && i >= intervals[active].to) active++;
    let sample = samples[i];
    if (active < intervals.length && i >= intervals[active].from) {
      const { from: start, to: end } = intervals[active];
      const fade = Math.min(1, (i - start) / 100, (end - i - 1) / 100);
      sample = silent ? 0 : 0.15 * fade * Math.sin(2 * Math.PI * 880 * (i - start) / RATE);
    }
    view.setInt16(44 + 2 * i, Math.round(Math.max(-1, Math.min(1, sample)) * 32767), true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}
