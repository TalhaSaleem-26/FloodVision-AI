import { createSHA256 } from "hash-wasm";

self.onmessage = async ({ data: file }: MessageEvent<File>) => {
  try {
    const hash = await createSHA256();
    for (let offset = 0; offset < file.size; offset += 1024 * 1024) {
      hash.update(new Uint8Array(await file.slice(offset, offset + 1024 * 1024).arrayBuffer()));
    }
    self.postMessage(hash.digest("hex"));
  } catch {
    self.postMessage(null);
  }
};
