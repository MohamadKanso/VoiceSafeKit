// Load Whisper only for audio. The text checker stays responsive and works
// without a model download. Audio never goes to a transcription endpoint.
import { pipeline, env } from "https://cdn.jsdelivr.net/npm/@xenova/transformers@2.17.2";

env.allowLocalModels = false;
env.useBrowserCache = true;
let model;

self.onmessage = async ({ data }) => {
  try {
    model ??= await pipeline("automatic-speech-recognition", "Xenova/whisper-tiny.en", {
      progress_callback(event) {
        if (event.status === "progress" && event.total && event.file.endsWith(".onnx")) {
          const progress = Math.round(event.loaded / event.total * 100);
          const part = event.file.includes("encoder") ? "encoder" : "decoder";
          self.postMessage({ status: "Loading speech " + part + " · " + progress + "%" });
        }
      },
    });
    self.postMessage({ status: "Transcribing on this device…" });
    const result = await model(data, {
      return_timestamps: "word",
      chunk_length_s: 30,
      stride_length_s: 5,
    });
    self.postMessage({ result });
  } catch {
    self.postMessage({ error: true });
  }
};
