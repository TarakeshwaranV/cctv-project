import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import type { Plugin } from "vite";

const projectDirectory = fileURLToPath(new URL(".", import.meta.url));
const screensDirectory = resolve(projectDirectory, "..", "..", "screens");
const imagesDirectory = resolve(projectDirectory, "..", "..", "images");
const screenFiles: Record<string, string> = {
  "/screens/landing/Landing.html": resolve(screensDirectory, "landing", "Landing.html"),
  "/screens/auth/Login.html": resolve(screensDirectory, "auth", "Login.html"),
  "/screens/audit-report/AuditReport.html": resolve(
    screensDirectory,
    "audit-report",
    "AuditReport.html"
  ),
  "/screens/audit-report/audit.js": resolve(
    screensDirectory,
    "audit-report",
    "audit.js"
  ),
  "/screens/command-minimal/CommandMinimal.html": resolve(
    screensDirectory,
    "command-minimal",
    "CommandMinimal.html"
  ),
  "/screens/tutorial/TutorialModal.html": resolve(
    screensDirectory,
    "tutorial",
    "TutorialModal.html"
  ),
  "/screens/command-atelier/CommandAtelier.html": resolve(
    screensDirectory,
    "command-minimal",
    "CommandMinimal.html"
  ),
  "/screens/command-minimal/demo.js": resolve(
    screensDirectory,
    "command-minimal",
    "demo.js"
  ),
};
const imageFiles: Record<string, string> = {
  "/screens/assets/cam_berth_09.jpg": resolve(screensDirectory, "assets", "cam_berth_09.jpg"),
  "/images/walkthrough_01_raw.jpg": resolve(imagesDirectory, "walkthrough_01_raw.jpg"),
  "/images/walkthrough_02_detection.jpg": resolve(imagesDirectory, "walkthrough_02_detection.jpg"),
  "/images/walkthrough_03_tracking.jpg": resolve(imagesDirectory, "walkthrough_03_tracking.jpg"),
  "/images/walkthrough_04_density.jpg": resolve(imagesDirectory, "walkthrough_04_density.jpg"),
  "/images/walkthrough_05_surge.jpg": resolve(imagesDirectory, "walkthrough_05_surge.jpg"),
  "/images/walkthrough_06_warning.jpg": resolve(imagesDirectory, "walkthrough_06_warning.jpg"),
  "/images/cap_unattended_obj_boxed.jpg": resolve(
    imagesDirectory,
    "cap_unattended_obj_boxed.jpg"
  ),
  "/images/cap_crowd_spillover_boxed.jpg": resolve(
    imagesDirectory,
    "cap_crowd_spillover_boxed.jpg"
  ),
  "/images/cap_blocked_exit.jpg": resolve(imagesDirectory, "cap_blocked_exit.jpg"),
  "/images/cap_waterlogging.jpg": resolve(imagesDirectory, "cap_waterlogging.jpg"),
};
const staticFiles = { ...screenFiles, ...imageFiles };
const landingPath = "/screens/landing/Landing.html";
const pipelineSettingsPath = "/screens/pipeline-settings/PipelineSettings.html";

const stitchScreensPlugin: Plugin = {
  name: "stitch-screen-exports",
  configureServer(server) {
    server.middlewares.use((request, response, next) => {
      const pathname = new URL(request.url ?? "/", "http://localhost").pathname;
      const filePath = staticFiles[pathname];

      if (
        pathname === "/" ||
        pathname.toLowerCase() === "/ops" ||
        pathname.toLowerCase() === "/screens/landing.html"
      ) {
        response.statusCode = 302;
        response.setHeader("Location", landingPath);
        response.end();
        return;
      }

      if (pathname === pipelineSettingsPath) {
        response.statusCode = 302;
        response.setHeader("Location", landingPath);
        response.end();
        return;
      }

      if (!filePath) {
        next();
        return;
      }

      response.setHeader(
        "Content-Type",
        pathname.endsWith(".jpg")
          ? "image/jpeg"
          : pathname.endsWith(".js")
            ? "text/javascript; charset=utf-8"
            : "text/html; charset=utf-8"
      );
      response.end(readFileSync(filePath));
    });
  },
  configurePreviewServer(server) {
    server.middlewares.use((request, response, next) => {
      const pathname = new URL(request.url ?? "/", "http://localhost").pathname;
      if (pathname !== "/" && pathname.toLowerCase() !== "/ops") {
        next();
        return;
      }

      response.statusCode = 302;
      response.setHeader("Location", landingPath);
      response.end();
    });
  },
  generateBundle() {
    for (const [pathname, filePath] of Object.entries(staticFiles)) {
      this.emitFile({
        type: "asset",
        fileName: pathname.slice(1),
        source: readFileSync(filePath),
      });
    }

  },
};

export default defineConfig({
  plugins: [stitchScreensPlugin],
  server: {
    host: "localhost",
    port: 5173,
    strictPort: true,
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
