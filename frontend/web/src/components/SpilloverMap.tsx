import { Network } from "lucide-react";
import type { AlertEvent, CameraStatusResponse } from "../types/schemas";
import { cpiSeverity, SEVERITY_STYLES } from "../lib/format";

interface SpilloverMapProps {
  cameras: CameraStatusResponse[];
  alerts: AlertEvent[];
  cpiThresholds: { warn: number; high: number; critical: number };
  onSelectCamera: (cameraId: string) => void;
}

const NODE_POSITIONS: [number, number][] = [
  [85, 62],
  [215, 42],
  [345, 72],
  [165, 118],
  [295, 122],
  [75, 122],
];

export function SpilloverMap({
  cameras,
  alerts,
  cpiThresholds,
  onSelectCamera,
}: SpilloverMapProps) {
  const nodes = cameras.slice(0, 6).map((cam, i) => {
    const [x, y] = NODE_POSITIONS[i] ?? [80 + i * 55, 75];
    return { cam, x, y };
  });

  // Build topology edges: explicit spillover alerts + adjacent chain
  const edgeSet = new Set<string>();
  const edges: { from: (typeof nodes)[number]; to: (typeof nodes)[number]; active: boolean }[] = [];

  const findNode = (id: string) => nodes.find((n) => n.cam.camera_id === id);

  alerts
    .filter((a) => a.hazard_type === "spillover" && a.linked_camera_id)
    .forEach((a) => {
      const from = findNode(a.camera_id);
      const to = a.linked_camera_id ? findNode(a.linked_camera_id) : undefined;
      if (from && to && from.cam.camera_id !== to.cam.camera_id) {
        const key = `${from.cam.camera_id}->${to.cam.camera_id}`;
        if (!edgeSet.has(key)) {
          edgeSet.add(key);
          edges.push({ from, to, active: true });
        }
      }
    });

  // Link consecutive cameras if not already linked to show corridor topology
  for (let i = 0; i < Math.min(2, nodes.length - 1); i++) {
    const from = nodes[i];
    const to = nodes[i + 1];
    const key = `${from.cam.camera_id}->${to.cam.camera_id}`;
    if (!edgeSet.has(key)) {
      edgeSet.add(key);
      edges.push({
        from,
        to,
        active: from.cam.latest_cpi >= cpiThresholds.high,
      });
    }
  }
  if (nodes.length >= 4) {
    const sim = nodes[3];
    const entry = nodes[0];
    const key = `${sim.cam.camera_id}->${entry.cam.camera_id}`;
    if (!edgeSet.has(key)) {
      edgeSet.add(key);
      edges.push({
        from: sim,
        to: entry,
        active: sim.cam.latest_cpi >= cpiThresholds.high,
      });
    }
  }

  return (
    <div className="rounded-2xl border border-ops-border bg-ops-panel/90 glass-panel p-3.5 shadow-glass">
      <div className="mb-1.5 flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Network className="h-3.5 w-3.5 text-ops-accent" />
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-text">
            Spillover Topology
          </h3>
        </div>
        <span className="font-mono text-[9px] text-ops-subtle">
          Click node to focus
        </span>
      </div>

      <svg viewBox="0 0 420 148" className="h-[142px] w-full">
        <defs>
          <marker
            id="arrow-active"
            markerWidth="6"
            markerHeight="6"
            refX="5"
            refY="3"
            orient="auto"
          >
            <path d="M0,0 L6,3 L0,6 Z" fill="#06b6d4" />
          </marker>
          <marker
            id="arrow-idle"
            markerWidth="6"
            markerHeight="6"
            refX="5"
            refY="3"
            orient="auto"
          >
            <path d="M0,0 L6,3 L0,6 Z" fill="#475569" />
          </marker>
        </defs>

        {/* Corridor links */}
        {edges.map(({ from, to, active }, idx) => (
          <line
            key={idx}
            x1={from.x}
            y1={from.y}
            x2={to.x}
            y2={to.y}
            stroke={active ? "#06b6d4" : "rgb(var(--ops-border))"}
            strokeWidth={active ? 2.2 : 1.4}
            strokeDasharray={active ? "6 4" : undefined}
            className={active ? "animate-flowDash" : ""}
            markerEnd={active ? "url(#arrow-active)" : "url(#arrow-idle)"}
            opacity={active ? 0.95 : 0.75}
          />
        ))}

        {/* Camera nodes */}
        {nodes.map(({ cam, x, y }) => {
          const sev = cpiSeverity(cam.latest_cpi, cpiThresholds);
          const hex = SEVERITY_STYLES[sev].hex;
          const hasFire = cam.active_hazards.includes("fire");
          return (
            <g
              key={cam.camera_id}
              onClick={() => onSelectCamera(cam.camera_id)}
              className="cursor-pointer"
            >
              {(sev === "HIGH" || sev === "CRITICAL" || hasFire) && (
                <circle
                  cx={x}
                  cy={y}
                  r="23"
                  fill="none"
                  stroke={hasFire ? "#ef4444" : hex}
                  strokeWidth="1.5"
                  opacity="0.35"
                  className="animate-pulse"
                />
              )}
              <circle
                cx={x}
                cy={y}
                r="17"
                fill="rgb(var(--ops-card))"
                stroke={hasFire ? "#ef4444" : hex}
                strokeWidth="2"
              />
              <text
                x={x}
                y={y + 3}
                textAnchor="middle"
                fill="rgb(var(--ops-text))"
                fontSize="9"
                fontFamily="monospace"
                fontWeight="700"
              >
                {cam.latest_cpi.toFixed(0)}
              </text>
              <text
                x={x}
                y={y + 29}
                textAnchor="middle"
                fill="rgb(var(--ops-muted))"
                fontSize="8.5"
                fontFamily="monospace"
              >
                {cam.camera_id}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
