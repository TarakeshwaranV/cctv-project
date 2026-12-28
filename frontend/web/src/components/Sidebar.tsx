import {
  Activity,
  Camera,
  Flame,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  ShieldCheck,
  SquareDashedMousePointer,
} from "lucide-react";
import type { NavTab } from "../types/schemas";

interface SidebarProps {
  activeTab: NavTab;
  onSelect: (tab: NavTab) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  criticalCount: number;
  cameraCount: number;
}

const NAV_ITEMS: { id: NavTab; label: string; desc: string; icon: typeof Camera }[] = [
  { id: "live", label: "Live Operations", desc: "Grid, CPI & alerts", icon: Camera },
  {
    id: "zones",
    label: "Zone Drawer",
    desc: "Polygons & exits",
    icon: SquareDashedMousePointer,
  },
  { id: "timeline", label: "Timeline Search", desc: "Semantic TF-IDF", icon: Search },
  {
    id: "forensics",
    label: "Forensics & PDF",
    desc: "SHA-256 chain",
    icon: ShieldCheck,
  },
  {
    id: "simulator",
    label: "Simulator & Health",
    desc: "Stress & VRAM",
    icon: Activity,
  },
];

export function Sidebar({
  activeTab,
  onSelect,
  collapsed,
  onToggleCollapse,
  criticalCount,
  cameraCount,
}: SidebarProps) {
  return (
    <aside
      className={`flex shrink-0 flex-col border-r border-ops-border bg-ops-panel/95 glass-panel transition-all duration-200 ${
        collapsed ? "w-[64px]" : "w-56"
      }`}
    >
      {/* Brand */}
      <div className="flex h-14 items-center justify-between border-b border-ops-border px-3.5">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-500/25 to-blue-600/25 ring-1 ring-cyan-500/40">
            <Flame className="h-4 w-4 text-ops-accent" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="truncate text-sm font-bold tracking-tight text-ops-text">
                Sentinel AI
              </div>
              <div className="truncate font-mono text-[9px] font-semibold uppercase tracking-widest text-ops-accent">
                War Room Ops
              </div>
            </div>
          )}
        </div>
        <button
          onClick={onToggleCollapse}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden rounded-lg p-1 text-ops-muted hover:bg-ops-hover hover:text-ops-text lg:inline-flex"
        >
          {collapsed ? (
            <PanelLeftOpen className="h-3.5 w-3.5" />
          ) : (
            <PanelLeftClose className="h-3.5 w-3.5" />
          )}
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 p-2">
        {NAV_ITEMS.map(({ id, label, desc, icon: Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              onClick={() => onSelect(id)}
              title={collapsed ? label : undefined}
              className={`group flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left transition ${
                active
                  ? "bg-cyan-500/15 text-ops-text ring-1 ring-cyan-500/40 shadow-sm"
                  : "text-ops-muted hover:bg-ops-hover hover:text-ops-text"
              }`}
            >
              <Icon
                className={`h-4 w-4 shrink-0 ${
                  active ? "text-ops-accent" : "text-ops-subtle group-hover:text-ops-text"
                }`}
              />
              {!collapsed && (
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold">{label}</span>
                    {id === "live" && criticalCount > 0 && (
                      <span className="rounded-full bg-red-500/20 px-1.5 py-0.5 font-mono text-[9px] font-bold text-red-400 ring-1 ring-red-500/40">
                        {criticalCount}
                      </span>
                    )}
                  </div>
                  <div className="truncate text-[10px] text-ops-subtle">{desc}</div>
                </div>
              )}
            </button>
          );
        })}
      </nav>

      {/* Footer status summary */}
      {!collapsed && (
        <div className="m-2 space-y-1 rounded-xl border border-ops-border bg-ops-card p-2.5">
          <div className="flex items-center justify-between text-[10px]">
            <span className="text-ops-muted">Streams</span>
            <span className="font-mono font-bold text-emerald-400">{cameraCount} active</span>
          </div>
          <div className="flex items-center justify-between text-[10px]">
            <span className="text-ops-muted">Privacy Gate</span>
            <span className="font-mono font-bold uppercase text-ops-accent">Haar Blur</span>
          </div>
        </div>
      )}
    </aside>
  );
}
