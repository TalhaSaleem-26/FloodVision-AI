export function checksum(file: File, signal: AbortSignal): Promise<string> {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const worker = new Worker(new URL("./hash.worker.ts", import.meta.url), { type: "module" });
    const finish = (digest?: string) => {
      signal.removeEventListener("abort", abort);
      worker.terminate();
      if (digest) resolve(digest);
      else reject(new Error("File checksum could not be completed."));
    };
    const abort = () => finish();
    signal.addEventListener("abort", abort, { once: true });
    worker.onerror = () => finish();
    worker.onmessage = ({ data }) => finish(typeof data === "string" ? data : undefined);
    worker.postMessage(file);
  });
}

export function putFile(url: string, type: string, file: File, signal: AbortSignal, progress: (bytes: number) => void) {
  return new Promise<void>((resolve, reject) => {
    signal.throwIfAborted();
    const target = new URL(url);
    if (target.protocol !== "https:" && !(target.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(target.hostname))) {
      throw new Error("The storage transfer requires HTTPS.");
    }
    const xhr = new XMLHttpRequest();
    const abort = () => xhr.abort();
    xhr.open("PUT", target.href);
    xhr.timeout = 300000;
    xhr.setRequestHeader("Content-Type", type);
    xhr.upload.onprogress = ({ loaded }) => progress(loaded);
    xhr.onloadend = () => {
      signal.removeEventListener("abort", abort);
      if (xhr.status >= 200 && xhr.status < 300) resolve();
      else reject(new Error("Storage transfer did not complete. Retry before the target expires."));
    };
    signal.addEventListener("abort", abort, { once: true });
    xhr.send(file);
  });
}
