import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type {
  AlertEvent,
  CameraRegisterRequest,
  CameraStatusResponse,
  CrowdMetrics,
  NavTab,
  SimulatorEventType,
  TelemetrySnapshot,
  WebSocketEvent,
  ZonePolygon,
} from "./types/schemas";
import { api, getInitialMockMode, getWsUrl, saveMockMode } from "./api/client";
import {
  INITIAL_MOCK_ALERTS,
  INITIAL_MOCK_CAMERAS,
  INITIAL_MOCK_METRICS,
  INITIAL_MOCK_TELEMETRY,
  INITIAL_MOCK_ZONES,
} from "./data/mockData";
import { cpiSeverity, playAlertChime } from "./lib/format";
import {
  applyTheme,
  loadSettings,
  saveSettings,
  type AppSettings,
} from "./lib/settings";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { AddCameraModal } from "./components/AddCameraModal";
import { IncidentCommanderDrawer } from "./components/IncidentCommanderDrawer";
import { SettingsModal } from "./components/SettingsModal";
import { AlertToastStack } from "./components/AlertToastStack";
import { SnapshotModal, type SnapshotModalData } from "./components/SnapshotModal";
import { LiveOpsPage } from "./pages/LiveOpsPage";
import { ZoneDrawerPage } from "./pages/ZoneDrawerPage";
import { TimelineSearchPage } from "./pages/TimelineSearchPage";
import { ForensicsReportsPage } from "./pages/ForensicsReportsPage";
import { SimulatorTelemetryPage } from "./pages/SimulatorTelemetryPage";

const TAB_TITLES: Record<NavTab, string> = {
  live: "Live Operations Center",
  zones: "Polygon Zone Drawer",
  timeline: "Incident Timeline & Semantic Search",
  forensics: "Forensics SHA-256 Chain & PDF Reports",
  simulator: "Stress Simulator & System Telemetry",
};

const stamp = () => new Date().toISOString().slice(11, 19);

export default function App() {
  const [settings, setSettings] = useState<AppSettings>(() => {
    const s = loadSettings();
    applyTheme(s.theme);
    return s;
  });
  const [useMock, setUseMock] = useState<boolean>(getInitialMockMode);
  const [activeTab, setActiveTab] = useState<NavTab>("live");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [audioEnabled, setAudioEnabled] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);

  const [cameras, setCameras] = useState<CameraStatusResponse[]>(INITIAL_MOCK_CAMERAS);
  const [zonesMap, setZonesMap] = useState<Record<string, ZonePolygon[]>>(INITIAL_MOCK_ZONES);
  const [metrics, setMetrics] = useState<CrowdMetrics>(INITIAL_MOCK_METRICS);
  const [alerts, setAlerts] = useState<AlertEvent[]>(INITIAL_MOCK_ALERTS);
  const [telemetry, setTelemetry] = useState<TelemetrySnapshot>(INITIAL_MOCK_TELEMETRY);
  const [toasts, setToasts] = useState<AlertEvent[]>([]);

  const [forecastHistory, setForecastHistory] = useState(() =>
    Array.from({ length: 12 }, (_, i) => {
      const base = 52 + i * 1.6 + Math.sin(i * 0.9) * 3;
      return {
        time: `-${(12 - i) * 10}s`,
        cpi: Number(base.toFixed(1)),
        projected: Number(Math.min(100, base + 7 + i * 0.4).toFixed(1)),
      };
    })
  );

  const [telemetryHistory, setTelemetryHistory] = useState(() =>
    Array.from({ length: 12 }, (_, i) => ({
      time: `-${(12 - i) * 5}s`,
      fps: Number((16.4 + Math.sin(i) * 1.4).toFixed(1)),
      vramPct: Number((22.4 + Math.cos(i * 0.6) * 0.8).toFixed(1)),
    }))
  );

  const [addCamOpen, setAddCamOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [selectedAlert, setSelectedAlert] = useState<AlertEvent | null>(null);
  const [snapshotData, setSnapshotData] = useState<SnapshotModalData | null>(null);

  const audioRef = useRef(audioEnabled);
  audioRef.current = audioEnabled;
  const thresholdsRef = useRef(settings);
  thresholdsRef.current = settings;

  const pushToast = useCallback((ev: AlertEvent) => {
    if (ev.severity === "CRITICAL" || ev.severity === "HIGH") {
      setToasts((prev) => [ev, ...prev.filter((t) => t.alert_id !== ev.alert_id)].slice(0, 4));
    }
  }, []);

  const dismissToast = useCallback((alertId: string) => {
    setToasts((prev) => prev.filter((t) => t.alert_id !== alertId));
  }, []);

  const handleSaveSettings = useCallback((next: AppSettings) => {
    setSettings(next);
    saveSettings(next);
    applyTheme(next.theme);
  }, []);

  const handleToggleTheme = useCallback(() => {
    setSettings((prev) => {
      const next: AppSettings = {
        ...prev,
        theme: prev.theme === "dark" ? "light" : "dark",
      };
      saveSettings(next);
      applyTheme(next.theme);
      return next;
    });
  }, []);

  useEffect(() => {
    applyTheme(settings.theme);
  }, [settings.theme]);

  // Load initial data whenever Mock ↔ Live mode or API URL changes
  useEffect(() => {
    let cancelled = false;
    setApiError(null);
    if (useMock) {
      setCameras(structuredClone(INITIAL_MOCK_CAMERAS));
      setZonesMap(structuredClone(INITIAL_MOCK_ZONES));
      setMetrics(structuredClone(INITIAL_MOCK_METRICS));
      setAlerts(structuredClone(INITIAL_MOCK_ALERTS));
      setTelemetry(structuredClone(INITIAL_MOCK_TELEMETRY));
      return;
    }

    Promise.all([
      api.listCameras(false),
      api.listAlerts(false, 80),
      api.getTelemetry(false),
    ])
      .then(([cams, evs, telem]) => {
        if (cancelled) return;
        setCameras(cams);
        setAlerts(evs);
        setTelemetry(telem);
      })
      .catch((err) => {
        if (!cancelled) {
          setApiError(err instanceof Error ? err.message : "Failed to reach backend.");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [useMock, settings.apiBaseUrl]);

  // Live WebSocket subscription
  useEffect(() => {
    if (useMock) {
      setWsConnected(false);
      return;
    }
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;
    let stopped = false;

    const connect = () => {
      if (stopped) return;
      ws = new WebSocket(getWsUrl());
      ws.onopen = () => {
        setWsConnected(true);
        setApiError(null);
      };
      ws.onclose = () => {
        setWsConnected(false);
        if (!stopped) retryTimer = window.setTimeout(connect, 2500);
      };
      ws.onerror = () => setWsConnected(false);
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data) as WebSocketEvent;
          if (msg.event === "metrics") {
            const m = msg.payload as unknown as CrowdMetrics;
            setMetrics(m);
            setForecastHistory((prev) => [
              ...prev.slice(-19),
              {
                time: stamp(),
                cpi: m.cpi_score,
                projected: Number(
                  Math.min(100, Math.max(m.cpi_score, m.surge_forecast_norm * 100)).toFixed(1)
                ),
              },
            ]);
          } else if (msg.event === "alert") {
            const a = msg.payload as unknown as AlertEvent;
            setAlerts((prev) => [a, ...prev].slice(0, 150));
            pushToast(a);
            if (audioRef.current && (a.severity === "HIGH" || a.severity === "CRITICAL")) {
              playAlertChime(a.severity);
            }
          } else if (msg.event === "telemetry") {
            const t = msg.payload as unknown as TelemetrySnapshot;
            setTelemetry(t);
            const pct =
              t.vram_total_mb > 0
                ? Number(((t.vram_used_mb / t.vram_total_mb) * 100).toFixed(1))
                : 0;
            setTelemetryHistory((prev) => [
              ...prev.slice(-23),
              { time: stamp(), fps: t.avg_fps, vramPct: pct },
            ]);
          }
        } catch {
          // Ignore malformed envelopes
        }
      };
    };

    connect();
    return () => {
      stopped = true;
      if (retryTimer) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [useMock, settings.wsUrl, pushToast]);

  // Mock simulation tick
  useEffect(() => {
    if (!useMock) return;
    const id = window.setInterval(() => {
      const th = thresholdsRef.current;
      setMetrics((prev) => {
        const delta = (Math.random() - 0.48) * 3.4;
        const nextCpi = Number(Math.max(12, Math.min(96, prev.cpi_score + delta)).toFixed(1));
        const risk = cpiSeverity(nextCpi, {
          warn: th.cpiWarn,
          high: th.cpiHigh,
          critical: th.cpiCritical,
        });
        const projected = Number(Math.min(100, nextCpi + 6 + Math.random() * 6).toFixed(1));
        setForecastHistory((h) => [...h.slice(-19), { time: stamp(), cpi: nextCpi, projected }]);
        return {
          ...prev,
          timestamp_utc: new Date().toISOString(),
          cpi_score: nextCpi,
          risk_level: risk,
          density_norm: Number(Math.min(1, nextCpi / 95).toFixed(2)),
          turbulence_tau_flow: Number(
            Math.max(0.1, Math.min(0.98, prev.turbulence_tau_flow + (Math.random() - 0.5) * 0.06)).toFixed(2)
          ),
          people_count: Math.max(8, Math.round(nextCpi * 0.92)),
        };
      });

      setTelemetry((prev) => {
        const fps = Number(Math.max(10, Math.min(26, prev.avg_fps + (Math.random() - 0.5) * 1.4)).toFixed(1));
        const vram = Number(Math.max(880, Math.min(1150, prev.vram_used_mb + (Math.random() - 0.5) * 14)).toFixed(1));
        const pct = Number(((vram / prev.vram_total_mb) * 100).toFixed(1));
        setTelemetryHistory((h) => [...h.slice(-23), { time: stamp(), fps, vramPct: pct }]);
        const avoided = prev.cloud_vlm_calls_avoided + 4;
        const total = avoided + prev.cloud_vlm_calls_made;
        return {
          ...prev,
          avg_fps: fps,
          vram_used_mb: vram,
          total_frames_processed: prev.total_frames_processed + 16,
          cloud_vlm_calls_avoided: avoided,
          api_calls_saved_percent: Number(((avoided / total) * 100).toFixed(1)),
          timestamp_utc: new Date().toISOString(),
        };
      });
    }, 2500);
    return () => window.clearInterval(id);
  }, [useMock]);

  const handleToggleMock = useCallback(() => {
    setUseMock((prev) => {
      const next = !prev;
      saveMockMode(next);
      return next;
    });
  }, []);

  const handleRegisterCamera = async (req: CameraRegisterRequest) => {
    const cam = await api.registerCamera(useMock, req);
    setCameras((prev) => [...prev, cam]);
    setZonesMap((prev) => ({ ...prev, [cam.camera_id]: [] }));
  };

  const handleTogglePrivacy = async (cameraId: string) => {
    const cam = cameras.find((c) => c.camera_id === cameraId);
    if (!cam) return;
    const nextBlur = !cam.privacy_blur_enabled;
    await api.togglePrivacy(useMock, cameraId, nextBlur);
    setCameras((prev) =>
      prev.map((c) => (c.camera_id === cameraId ? { ...c, privacy_blur_enabled: nextBlur } : c))
    );
  };

  const handleToggleFlood = async (cameraId: string) => {
    const cam = cameras.find((c) => c.camera_id === cameraId);
    if (!cam) return;
    const nextFlood = !cam.flood_mode_enabled;
    await api.toggleFloodMode(useMock, cameraId, nextFlood);
    setCameras((prev) =>
      prev.map((c) => (c.camera_id === cameraId ? { ...c, flood_mode_enabled: nextFlood } : c))
    );
  };

  const handleDeleteCamera = async (cameraId: string) => {
    await api.deleteCamera(useMock, cameraId);
    setCameras((prev) => prev.filter((c) => c.camera_id !== cameraId));
  };

  const handleSaveZones = async (cameraId: string, zones: ZonePolygon[]) => {
    await api.saveZones(useMock, cameraId, zones);
    setZonesMap((prev) => ({ ...prev, [cameraId]: zones }));
  };

  const handleInjectEvent = async (eventType: SimulatorEventType, intensity: number) => {
    if (!useMock) {
      await api.injectSimulator(false, {
        camera_id: "sim-01",
        event_type: eventType,
        intensity,
      });
      return;
    }

    const nowIso = new Date().toISOString();
    if (eventType === "reset" || eventType === "normal") {
      setCameras((prev) =>
        prev.map((c) =>
          c.camera_id === "sim-01" ? { ...c, latest_cpi: 22.8, active_hazards: [] } : c
        )
      );
      setMetrics((m) => ({
        ...m,
        camera_id: "sim-01",
        cpi_score: 22.8,
        risk_level: "INFO",
        people_count: 14,
      }));
      return;
    }

    const cpiTarget = Math.min(98, 45 + intensity * 50);
    const sev = eventType === "fire" || cpiTarget >= settings.cpiCritical ? "CRITICAL" : "HIGH";
    const hazardMap = {
      surge: "crowd_crush",
      block_exit: "blocked_exit",
      fire: "fire",
    } as const;
    const hType = hazardMap[eventType];
    const summaryMap = {
      surge: `Simulated crowd crush spike (CPI ${cpiTarget.toFixed(1)}, intensity ${(intensity * 100).toFixed(0)}%) on sim-01.`,
      block_exit: `Simulated exit blockage detected inside Virtual Corridor gate (dwell 12.4s).`,
      fire: `Simulated flame & early smoke plume confirmed (5-of-6 frames) in sim-01.`,
    };

    const newAlert: AlertEvent = {
      alert_id: `sim-${Math.random().toString(16).slice(2, 7)}`,
      camera_id: "sim-01",
      hazard_type: hType,
      severity: sev,
      confidence: Number((0.75 + intensity * 0.22).toFixed(2)),
      timestamp_utc: nowIso,
      cpi_score: Number(cpiTarget.toFixed(1)),
      persistence_hits: 5,
      persistence_window: 6,
      summary: summaryMap[eventType],
      boxes: [],
      metadata: { simulated: true, intensity },
    };

    setAlerts((prev) => [newAlert, ...prev]);
    pushToast(newAlert);
    setCameras((prev) =>
      prev.map((c) =>
        c.camera_id === "sim-01"
          ? {
              ...c,
              latest_cpi: Number(cpiTarget.toFixed(1)),
              active_hazards: Array.from(new Set([...c.active_hazards, hType])),
            }
          : c
      )
    );
    setMetrics((m) => ({
      ...m,
      camera_id: "sim-01",
      cpi_score: Number(cpiTarget.toFixed(1)),
      risk_level: cpiSeverity(cpiTarget, {
        warn: settings.cpiWarn,
        high: settings.cpiHigh,
        critical: settings.cpiCritical,
      }),
      people_count: Math.round(cpiTarget * 0.95),
    }));
    if (audioEnabled) playAlertChime(sev);
  };

  const criticalCount = useMemo(
    () => alerts.filter((a) => a.severity === "CRITICAL").length,
    [alerts]
  );

  const selectedLocation = useMemo(() => {
    if (!selectedAlert) return "Main Zone";
    return (
      cameras.find((c) => c.camera_id === selectedAlert.camera_id)?.location_label ?? "Main Zone"
    );
  }, [selectedAlert, cameras]);

  return (
    <div className="flex h-screen overflow-hidden bg-ops-bg text-ops-text">
      <Sidebar
        activeTab={activeTab}
        onSelect={setActiveTab}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((v) => !v)}
        criticalCount={criticalCount}
        cameraCount={cameras.length}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <TopBar
          title={TAB_TITLES[activeTab]}
          useMock={useMock}
          onToggleMock={handleToggleMock}
          wsConnected={wsConnected}
          audioEnabled={audioEnabled}
          onToggleAudio={() => setAudioEnabled((v) => !v)}
          theme={settings.theme}
          onToggleTheme={handleToggleTheme}
          onOpenSettings={() => setSettingsOpen(true)}
          telemetry={telemetry}
          provider={telemetry.active_provider}
          onOpenAddCamera={() => setAddCamOpen(true)}
          apiError={apiError}
        />

        <main
          className={`ops-grid-bg flex-1 overflow-y-auto ${
            settings.density === "compact" ? "p-3" : "p-4 lg:p-5"
          }`}
        >
          {activeTab === "live" && (
            <LiveOpsPage
              cameras={cameras}
              zonesMap={zonesMap}
              metrics={metrics}
              telemetry={telemetry}
              forecastHistory={forecastHistory}
              alerts={alerts}
              settings={settings}
              useMock={useMock}
              onTogglePrivacy={handleTogglePrivacy}
              onToggleFlood={handleToggleFlood}
              onDeleteCamera={handleDeleteCamera}
              onSelectAlert={setSelectedAlert}
              onPreviewSnapshot={setSnapshotData}
            />
          )}
          {activeTab === "zones" && (
            <ZoneDrawerPage
              cameras={cameras}
              zonesMap={zonesMap}
              useMock={useMock}
              onSaveZones={handleSaveZones}
            />
          )}
          {activeTab === "timeline" && (
            <TimelineSearchPage
              cameras={cameras}
              alerts={alerts}
              useMock={useMock}
              onSelectAlert={setSelectedAlert}
            />
          )}
          {activeTab === "forensics" && (
            <ForensicsReportsPage useMock={useMock} onPreviewSnapshot={setSnapshotData} />
          )}
          {activeTab === "simulator" && (
            <SimulatorTelemetryPage
              telemetry={telemetry}
              telemetryHistory={telemetryHistory}
              useMock={useMock}
              onInjectEvent={handleInjectEvent}
            />
          )}
        </main>
      </div>

      <AlertToastStack
        toasts={toasts}
        autoDismiss={settings.autoDismissToasts}
        onDismiss={dismissToast}
        onOpenPlaybook={setSelectedAlert}
      />

      <SnapshotModal
        data={snapshotData}
        useMock={useMock}
        onClose={() => setSnapshotData(null)}
      />

      <AddCameraModal
        open={addCamOpen}
        onClose={() => setAddCamOpen(false)}
        onSubmit={handleRegisterCamera}
      />

      {settingsOpen && (
        <SettingsModal
          open={settingsOpen}
          settings={settings}
          onSave={handleSaveSettings}
          onClose={() => setSettingsOpen(false)}
        />
      )}

      <IncidentCommanderDrawer
        alert={selectedAlert}
        locationLabel={selectedLocation}
        useMock={useMock}
        onClose={() => setSelectedAlert(null)}
      />
    </div>
  );
}
