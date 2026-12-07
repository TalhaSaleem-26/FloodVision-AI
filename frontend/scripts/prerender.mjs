import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createServer } from "vite";

const descriptions = [
  ["/", "Geospatial intelligence beyond the surface", "Explore FloodVision-AI, a research prototype for surface-water segmentation and geospatial analysis."],
  ["/research", "Research benchmarks", "Compare FloodVision-AI models on validation and independently held-out geographic test data."],
  ["/methodology", "Methodology and architecture", "Follow the SAR processing workflow, geospatial analytics and local system architecture."],
  ["/about", "About FloodVision-AI", "Project scope, scientific limitations and documentation for FloodVision-AI."],
];
const vite = await createServer({ server: { middlewareMode: true, ws: false }, appType: "custom" });
try {
  const { render } = await vite.ssrLoadModule("/src/features/public/prerender.tsx");
  const template = await readFile("dist/index.html", "utf8");
  const value = vite.config.env.VITE_PUBLIC_ORIGIN;
  let origin;
  if (value) {
    const url = new URL(value);
    if (url.protocol !== "https:" || url.username || url.password || url.href !== url.origin + "/") {
      throw new Error("VITE_PUBLIC_ORIGIN must be an HTTPS origin.");
    }
    origin = url.origin;
  }
  for (const [path, name, description] of descriptions) {
    const title = name + " · FloodVision-AI";
    const directory = "dist" + (path === "/" ? "" : path);
    const metadata = origin
      ? '<link rel="canonical" href="' + origin + path + '" /><meta property="og:url" content="' + origin + path + '" />'
      : "";
    const html = template.replace(/<title>.*?<\/title>/, "<title>" + title + "</title>")
      .replace(/(name="description" content=")[^"]*/, "$1" + description)
      .replace(/(property="og:description" content=")[^"]*/, "$1" + description)
      .replace(/(property="og:title" content=")[^"]*/, "$1" + title)
      .replace("</head>", metadata + "</head>")
      .replace('<div id="root"></div>', () => '<div id="root" data-path="' + path + '">' + render(path) + "</div>");
    await mkdir(directory, { recursive: true });
    await writeFile(directory + "/index.html", html);
  }
} finally {
  await vite.close();
}
