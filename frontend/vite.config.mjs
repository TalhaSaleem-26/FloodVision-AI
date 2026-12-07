import { defineConfig, loadEnv } from "vite";

const publicPages = new Set(["/research", "/methodology", "/about"]);

export default defineConfig(({ mode }) => {
  const target = loadEnv(mode, process.cwd(), "FLOODVISION_").FLOODVISION_LOCAL_API_PROXY;
  const proxy = target ? { "/api/v1": { target } } : undefined;
  return {
  server: { proxy },
  preview: { proxy },
  plugins: [{
    name: "public-preview-clean-paths",
    configurePreviewServer(server) {
      server.middlewares.use((request, _response, next) => {
        const [path, query] = (request.url ?? "").split("?", 2);
        if (publicPages.has(path)) request.url = path + "/" + (query ? "?" + query : "");
        next();
      });
    },
  }],
  };
});
