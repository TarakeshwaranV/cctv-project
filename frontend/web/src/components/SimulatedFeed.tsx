import { useEffect, useRef } from "react";
import type { CameraStatusResponse, ZonePolygon } from "../types/schemas";
import { ZONE_COLORS } from "../lib/format";

interface SimulatedFeedProps {
  camera: CameraStatusResponse;
  blurEnabled: boolean;
  overlaysEnabled: boolean;
  zones?: ZonePolygon[];
}

interface Agent {
  x: number;
  y: number;
  vx: number;
  vy: number;
  id: number;
}

export function SimulatedFeed({
  camera,
  blurEnabled,
  overlaysEnabled,
  zones = [],
}: SimulatedFeedProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const count = Math.max(5, Math.min(34, Math.round(camera.latest_cpi / 2.8)));
    const seed = camera.camera_id.split("").reduce((a, c) => a + c.charCodeAt(0), 0);
    const agents: Agent[] = Array.from({ length: count }, (_, i) => ({
      x: ((seed * 37 + i * 73) % 88) / 100 + 0.06,
      y: ((seed * 19 + i * 41) % 72) / 100 + 0.16,
      vx: (((i + seed) % 7) - 3) * 0.00055,
      vy: (((i * 3 + seed) % 5) - 2) * 0.00045,
      id: i + 1,
    }));

    const hasFire = camera.active_hazards.includes("fire");
    const hasSmoke = camera.active_hazards.includes("smoke");
    let frame = 0;
    let raf = 0;

    const render = () => {
      frame += 1;
      const w = canvas.width;
      const h = canvas.height;

      // Dark perspective corridor background
      const bg = ctx.createLinearGradient(0, 0, 0, h);
      bg.addColorStop(0, "#0b1220");
      bg.addColorStop(0.5, "#111b2e");
      bg.addColorStop(1, "#090f1c");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, w, h);

      // Floor grid perspective lines
      ctx.strokeStyle = "rgba(56, 189, 248, 0.09)";
      ctx.lineWidth = 1;
      for (let i = 0; i <= 6; i++) {
        const y = h * 0.35 + (h * 0.65 * i) / 6;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }
      for (let i = -3; i <= 3; i++) {
        ctx.beginPath();
        ctx.moveTo(w * 0.5 + i * w * 0.07, h * 0.2);
        ctx.lineTo(w * 0.5 + i * w * 0.22, h);
        ctx.stroke();
      }

      // Optional zone polygons
      if (overlaysEnabled) {
        zones.forEach((z) => {
          if (z.points.length < 3) return;
          const zc = ZONE_COLORS[z.zone_type];
          ctx.beginPath();
          z.points.forEach(([px, py], idx) => {
            if (idx === 0) ctx.moveTo(px * w, py * h);
            else ctx.lineTo(px * w, py * h);
          });
          ctx.closePath();
          ctx.fillStyle = zc.fill;
          ctx.fill();
          ctx.strokeStyle = zc.stroke;
          ctx.lineWidth = 1.5;
          ctx.stroke();

          ctx.fillStyle = zc.stroke;
          ctx.font = "600 10px monospace";
          ctx.fillText(z.name, z.points[0][0] * w + 4, z.points[0][1] * h + 12);
        });
      }

      // Subtle thermal density heatmap blobs
      if (overlaysEnabled) {
        agents.forEach((a) => {
          const cx = a.x * w;
          const cy = a.y * h + 12;
          const rad = camera.latest_cpi >= 70 ? 34 : 24;
          const g = ctx.createRadialGradient(cx, cy, 2, cx, cy, rad);
          if (camera.latest_cpi >= 70) {
            g.addColorStop(0, "rgba(239, 68, 68, 0.24)");
            g.addColorStop(0.6, "rgba(249, 115, 22, 0.10)");
          } else {
            g.addColorStop(0, "rgba(6, 182, 212, 0.16)");
          }
          g.addColorStop(1, "rgba(0,0,0,0)");
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(cx, cy, rad, 0, Math.PI * 2);
          ctx.fill();
        });
      }

      // Flood water tint when enabled
      if (camera.flood_mode_enabled) {
        ctx.fillStyle = "rgba(14, 165, 233, 0.18)";
        ctx.fillRect(0, h * 0.58, w, h * 0.42);
      }

      // Simulated fire & early smoke plume
      if (hasSmoke || hasFire) {
        const fx = w * 0.72;
        const fy = h * 0.48;
        const pulse = Math.sin(frame * 0.16) * 4;
        const smokeG = ctx.createRadialGradient(fx, fy - 24, 6, fx, fy - 34, 52 + pulse);
        smokeG.addColorStop(0, "rgba(203, 213, 225, 0.35)");
        smokeG.addColorStop(1, "rgba(148, 163, 184, 0)");
        ctx.fillStyle = smokeG;
        ctx.beginPath();
        ctx.arc(fx, fy - 32, 52 + pulse, 0, Math.PI * 2);
        ctx.fill();

        if (hasFire) {
          const fireG = ctx.createRadialGradient(fx, fy, 4, fx, fy, 30 + pulse);
          fireG.addColorStop(0, "rgba(254, 240, 138, 0.92)");
          fireG.addColorStop(0.4, "rgba(249, 115, 22, 0.72)");
          fireG.addColorStop(1, "rgba(239, 68, 68, 0)");
          ctx.fillStyle = fireG;
          ctx.beginPath();
          ctx.arc(fx, fy, 30 + pulse, 0, Math.PI * 2);
          ctx.fill();
          if (overlaysEnabled) {
            ctx.strokeStyle = "#ef4444";
            ctx.lineWidth = 1.8;
            ctx.strokeRect(fx - 26, fy - 28, 52, 52);
            ctx.fillStyle = "#fca5a5";
            ctx.font = "bold 9px monospace";
            ctx.fillText("FIRE 0.93 [5/6]", fx - 26, fy - 32);
          }
        }
      }

      // Move & draw tracked people with privacy face blur
      agents.forEach((a) => {
        const surge = camera.latest_cpi >= 70 ? 2.1 : 1.0;
        a.x += a.vx * surge;
        a.y += a.vy * surge;
        if (a.x < 0.06 || a.x > 0.94) a.vx *= -1;
        if (a.y < 0.16 || a.y > 0.88) a.vy *= -1;

        const px = a.x * w;
        const py = a.y * h;
        const bw = 16;
        const bh = 32;

        // Body silhouette
        ctx.fillStyle = "#334155";
        ctx.fillRect(px - bw * 0.35, py - bh * 0.1, bw * 0.7, bh * 0.55);

        // Head — blurred vs clear indicator
        if (blurEnabled) {
          ctx.fillStyle = "rgba(148, 163, 184, 0.45)";
          ctx.beginPath();
          ctx.arc(px, py - bh * 0.25, 6.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "rgba(6, 182, 212, 0.5)";
          ctx.lineWidth = 0.8;
          ctx.stroke();
        } else {
          ctx.fillStyle = "#cbd5e1";
          ctx.beginPath();
          ctx.arc(px, py - bh * 0.25, 4.5, 0, Math.PI * 2);
          ctx.fill();
        }

        if (overlaysEnabled) {
          ctx.strokeStyle = "rgba(16, 185, 129, 0.75)";
          ctx.lineWidth = 1;
          ctx.strokeRect(px - bw / 2, py - bh / 2, bw, bh);

          // Flow vector arrow
          ctx.strokeStyle = "rgba(6, 182, 212, 0.7)";
          ctx.beginPath();
          ctx.moveTo(px, py);
          ctx.lineTo(px + a.vx * 18000, py + a.vy * 18000);
          ctx.stroke();
        }
      });

      // Top HUD line
      if (overlaysEnabled) {
        const hudColor =
          camera.latest_cpi >= 85
            ? "#ef4444"
            : camera.latest_cpi >= 70
              ? "#f97316"
              : "#34d399";
        ctx.fillStyle = "rgba(6, 11, 20, 0.72)";
        ctx.fillRect(0, 0, w, 24);
        ctx.fillStyle = hudColor;
        ctx.font = "600 10px monospace";
        ctx.fillText(
          `CPI ${camera.latest_cpi.toFixed(1)} | ${camera.fps.toFixed(1)} FPS | BLUR ${
            blurEnabled ? "ON" : "OFF"
          }${camera.flood_mode_enabled ? " | FLOOD ON" : ""}`,
          8,
          15
        );
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(
          new Date().toISOString().slice(11, 19) + "Z",
          w - 60,
          15
        );
      }

      raf = requestAnimationFrame(render);
    };

    raf = requestAnimationFrame(render);
    return () => cancelAnimationFrame(raf);
  }, [camera.camera_id, camera.latest_cpi, camera.fps, camera.flood_mode_enabled, camera.active_hazards, blurEnabled, overlaysEnabled, zones]);

  return (
    <canvas
      ref={canvasRef}
      width={480}
      height={270}
      className="h-full w-full object-cover"
    />
  );
}
