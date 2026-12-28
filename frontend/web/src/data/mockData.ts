import type {
  AlertEvent,
  AuditRecord,
  AuditVerifyResponse,
  CameraStatusResponse,
  CrowdMetrics,
  PlaybookLanguage,
  PlaybookRequest,
  PlaybookResponse,
  TelemetrySnapshot,
  ZonePolygon,
} from "../types/schemas";

/**
 * Seed mock dataset aligned directly with `docs/mock_payloads/sample_events.json`
 * so the dashboard is immediately functional with `VITE_USE_MOCK=true`.
 */

const nowMinus = (sec: number) => new Date(Date.now() - sec * 1000).toISOString();

export const INITIAL_MOCK_ZONES: Record<string, ZonePolygon[]> = {
  "cam-01": [
    {
      zone_id: "zone-exit-a",
      name: "Exit Gate A",
      zone_type: "exit",
      points: [
        [0.08, 0.58],
        [0.36, 0.58],
        [0.42, 0.92],
        [0.06, 0.92],
      ],
      area_m2: 28,
      max_capacity: 22,
    },
    {
      zone_id: "zone-choke-1",
      name: "Turnstile Choke",
      zone_type: "choke_point",
      points: [
        [0.52, 0.34],
        [0.86, 0.34],
        [0.9, 0.72],
        [0.48, 0.72],
      ],
      area_m2: 34,
      max_capacity: 30,
    },
  ],
  "cam-02": [
    {
      zone_id: "zone-rest-1",
      name: "Electrical Room",
      zone_type: "restricted",
      points: [
        [0.64, 0.22],
        [0.92, 0.22],
        [0.92, 0.6],
        [0.64, 0.6],
      ],
      area_m2: 18,
      max_capacity: 2,
    },
  ],
  "cam-03": [
    {
      zone_id: "zone-flood-1",
      name: "Underpass Basin",
      zone_type: "flood_zone",
      points: [
        [0.12, 0.55],
        [0.88, 0.55],
        [0.95, 0.92],
        [0.05, 0.92],
      ],
      area_m2: 65,
      max_capacity: null,
    },
  ],
  "sim-01": [],
};

export const INITIAL_MOCK_CAMERAS: CameraStatusResponse[] = [
  {
    camera_id: "cam-01",
    name: "Main Gate Entry",
    source_type: "upload",
    location_label: "North Concourse",
    online: true,
    fps: 18.4,
    stream_url: "http://localhost:8000/api/cameras/cam-01/stream",
    privacy_blur_enabled: true,
    active_hazards: ["crowd_surge"],
    latest_cpi: 71.2,
    flood_mode_enabled: false,
    zones: INITIAL_MOCK_ZONES["cam-01"],
  },
  {
    camera_id: "cam-02",
    name: "East Corridor Hall",
    source_type: "rtsp",
    location_label: "East Wing",
    online: true,
    fps: 14.8,
    stream_url: "http://localhost:8000/api/cameras/cam-02/stream",
    privacy_blur_enabled: true,
    active_hazards: ["fire", "smoke"],
    latest_cpi: 54.6,
    flood_mode_enabled: false,
    zones: INITIAL_MOCK_ZONES["cam-02"],
  },
  {
    camera_id: "cam-03",
    name: "South Underpass",
    source_type: "hls",
    location_label: "Roadway Level B1",
    online: true,
    fps: 16.1,
    stream_url: "http://localhost:8000/api/cameras/cam-03/stream",
    privacy_blur_enabled: true,
    active_hazards: ["blocked_exit"],
    latest_cpi: 39.4,
    flood_mode_enabled: true,
    zones: INITIAL_MOCK_ZONES["cam-03"],
  },
  {
    camera_id: "sim-01",
    name: "Stress-Test Simulator",
    source_type: "simulator",
    location_label: "Virtual Corridor",
    online: true,
    fps: 20.0,
    stream_url: "http://localhost:8000/api/cameras/sim-01/stream",
    privacy_blur_enabled: true,
    active_hazards: [],
    latest_cpi: 22.8,
    flood_mode_enabled: false,
    zones: [],
  },
];

export const INITIAL_MOCK_METRICS: CrowdMetrics = {
  timestamp_utc: nowMinus(1),
  camera_id: "cam-01",
  people_count: 68,
  density_rho_per_m2: 3.4,
  density_norm: 0.68,
  turbulence_tau_flow: 0.72,
  velocity_var_norm: 0.61,
  surge_forecast_norm: 0.85,
  forecast_horizon_min: 5,
  eta_to_critical_min: 4.2,
  inflow_rate_per_min: 24.5,
  outflow_rate_per_min: 14.0,
  cpi_score: 71.2,
  risk_level: "HIGH",
};

export const INITIAL_MOCK_ALERTS: AlertEvent[] = [
  {
    alert_id: "alt-0001",
    incident_id: "inc-20261227-01",
    camera_id: "cam-01",
    linked_camera_id: "cam-02",
    hazard_type: "crowd_surge",
    severity: "HIGH",
    confidence: 0.89,
    timestamp_utc: nowMinus(12),
    cpi_score: 71.2,
    persistence_hits: 4,
    persistence_window: 6,
    zone_id: "zone-exit-a",
    summary:
      "High crowd pressure building near Main Gate Exit A; inflow exceeds outflow by 10.5 people/min.",
    boxes: [
      { x1: 120, y1: 180, x2: 168, y2: 295, label: "person", confidence: 0.91, track_id: 14 },
    ],
    redacted_snapshot_path: "data/snapshots/alt-0001_red.jpg",
    metadata: { eta_to_critical_min: 4.2, blurred: true },
  },
  {
    alert_id: "alt-0002",
    incident_id: "inc-20261227-02",
    camera_id: "cam-02",
    hazard_type: "fire",
    severity: "CRITICAL",
    confidence: 0.93,
    timestamp_utc: nowMinus(48),
    cpi_score: 54.6,
    persistence_hits: 5,
    persistence_window: 6,
    zone_id: "zone-rest-1",
    summary: "Fire flame region confirmed near East Corridor utility alcove (5-of-6 frames, yolo_finetuned).",
    boxes: [{ x1: 310, y1: 140, x2: 398, y2: 230, label: "yellow_orange_fire", confidence: 0.93 }],
    redacted_snapshot_path: "data/snapshots/alt-0002_red.jpg",
    metadata: { mode: "yolo_finetuned", blurred: true },
  },
  {
    alert_id: "alt-0003",
    incident_id: "inc-20261227-02",
    camera_id: "cam-02",
    hazard_type: "smoke",
    severity: "HIGH",
    confidence: 0.88,
    timestamp_utc: nowMinus(65),
    cpi_score: 50.1,
    persistence_hits: 4,
    persistence_window: 6,
    summary: "Early white_gray_smoke plume detected rising along East Corridor ceiling.",
    boxes: [{ x1: 280, y1: 72, x2: 430, y2: 160, label: "white_gray_smoke", confidence: 0.88 }],
    redacted_snapshot_path: "data/snapshots/alt-0003_red.jpg",
    metadata: { mode: "yolo_finetuned", blurred: true },
  },
  {
    alert_id: "alt-0004",
    incident_id: "inc-20261227-03",
    camera_id: "cam-01",
    linked_camera_id: "cam-02",
    hazard_type: "spillover",
    severity: "HIGH",
    confidence: 0.81,
    timestamp_utc: nowMinus(110),
    cpi_score: 68.4,
    persistence_hits: 4,
    persistence_window: 6,
    summary:
      "Cross-camera spillover: surge from cam-01 reached cam-02 in 18.5s (anon body-cue sim=0.74).",
    boxes: [],
    metadata: { source_camera: "cam-01", target_camera: "cam-02", elapsed_sec: 18.5 },
  },
  {
    alert_id: "alt-0005",
    incident_id: "inc-20261227-04",
    camera_id: "cam-03",
    hazard_type: "blocked_exit",
    severity: "WARN",
    confidence: 0.77,
    timestamp_utc: nowMinus(195),
    cpi_score: 39.4,
    persistence_hits: 6,
    persistence_window: 6,
    zone_id: "zone-flood-1",
    summary: "Exit lane partially obstructed by stalled vehicle near South Underpass.",
    boxes: [],
    metadata: { dwell_sec: 14.2, blurred: true },
  },
  {
    alert_id: "alt-0006",
    incident_id: "inc-20261227-05",
    camera_id: "cam-01",
    hazard_type: "fall",
    severity: "HIGH",
    confidence: 0.84,
    timestamp_utc: nowMinus(310),
    cpi_score: 48.0,
    persistence_hits: 4,
    persistence_window: 6,
    summary: "Possible human collapse (track #27): immobile 4.6s (aspect 1.48, torso angle 74.2 deg).",
    boxes: [{ x1: 210, y1: 260, x2: 315, y2: 332, label: "fall:4.6s", confidence: 0.84, track_id: 27 }],
    metadata: { track_id: 27, dwell_sec: 4.6, torso_angle_deg: 74.2 },
  },
  {
    alert_id: "alt-0007",
    incident_id: "inc-20261227-06",
    camera_id: "cam-03",
    hazard_type: "unattended_item",
    severity: "WARN",
    confidence: 0.73,
    timestamp_utc: nowMinus(420),
    cpi_score: 29.5,
    persistence_hits: 5,
    persistence_window: 6,
    summary: "Unattended backpack stationary for 34s with no owner within 120px.",
    boxes: [],
    metadata: { dwell_sec: 34, blurred: true },
  },
  {
    alert_id: "alt-0008",
    incident_id: "inc-20261227-07",
    camera_id: "cam-02",
    hazard_type: "restricted_entry",
    severity: "HIGH",
    confidence: 0.9,
    timestamp_utc: nowMinus(590),
    cpi_score: 33.1,
    persistence_hits: 4,
    persistence_window: 6,
    zone_id: "zone-rest-1",
    summary: "Unauthorized entry detected inside Electrical Room polygon zone.",
    boxes: [],
    metadata: { zone_name: "Electrical Room", blurred: true },
  },
];

export const INITIAL_MOCK_TELEMETRY: TelemetrySnapshot = {
  timestamp_utc: nowMinus(1),
  active_cameras: 4,
  avg_fps: 17.3,
  avg_latency_ms: 58.4,
  cpu_percent: 38.5,
  ram_used_mb: 1420.0,
  gpu_name: "NVIDIA GeForce RTX 2050 (Mock)",
  vram_used_mb: 949.8,
  vram_total_mb: 4096.0,
  total_frames_processed: 12480,
  cloud_vlm_calls_made: 6,
  cloud_vlm_calls_avoided: 6234,
  api_calls_saved_percent: 99.9,
  active_provider: "groq",
};

function pseudoHash(seed: string): string {
  let h1 = 0xdeadbeef ^ seed.length;
  let h2 = 0x41c6ce57 ^ seed.length;
  for (let i = 0; i < seed.length; i++) {
    const ch = seed.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  const part = (n: number) => (n >>> 0).toString(16).padStart(8, "0");
  return (part(h1) + part(h2) + part(h1 ^ h2) + part(h1 + h2)).repeat(2).slice(0, 64);
}

export const INITIAL_MOCK_AUDIT: AuditRecord[] = (() => {
  let prev = "0".repeat(64);
  return INITIAL_MOCK_ALERTS.map((ev, idx) => {
    const meta = JSON.stringify({
      alert_id: ev.alert_id,
      blurred: true,
      cpi: ev.cpi_score,
      hazard: ev.hazard_type,
    });
    const digest = pseudoHash(`frame:${ev.alert_id}:${ev.timestamp_utc}`);
    const hash = pseudoHash(`${prev}|${digest}|${meta}|${ev.timestamp_utc}`);
    const rec: AuditRecord = {
      index: idx,
      record_id: `rec-${String(idx + 1).padStart(4, "0")}`,
      alert_id: ev.alert_id,
      camera_id: ev.camera_id,
      hazard_type: ev.hazard_type,
      severity: ev.severity,
      timestamp_utc: ev.timestamp_utc,
      prev_hash: prev,
      frame_digest_sha256: digest,
      metadata_json: meta,
      record_hash: hash,
      redacted_snapshot_path: ev.redacted_snapshot_path ?? null,
    };
    prev = hash;
    return rec;
  });
})();

export const MOCK_AUDIT_VERIFY_OK: AuditVerifyResponse = {
  valid: true,
  checked_records: INITIAL_MOCK_AUDIT.length,
  broken_index: null,
  broken_record_id: null,
  message: `All ${INITIAL_MOCK_AUDIT.length} SHA-256 chain records verified intact.`,
  verified_at_utc: new Date().toISOString(),
};

const PLAYBOOK_TRANSLATIONS: Record<
  PlaybookLanguage,
  {
    actions: Record<string, string[]>;
    pa: Record<string, string>;
    summary: (req: PlaybookRequest) => string;
    sms: (req: PlaybookRequest) => string;
  }
> = {
  en: {
    actions: {
      default: [
        "Pause inbound entry flow at the affected zone turnstiles immediately.",
        "Open auxiliary exit gates to relieve bottleneck pressure.",
        "Deploy ground stewards with megaphones to keep movement calm and steady.",
        "Alert medical standby team and verify clear emergency vehicle lane.",
      ],
      fire: [
        "Trigger Zone Fire Alarm and isolate electrical feed in the affected corridor.",
        "Direct occupants via smoke-free opposite exits; keep elevators locked.",
        "Dispatch trained fire marshals with CO₂/ABC extinguishers only if safe.",
        "Notify Fire & Rescue command with redacted camera location tag.",
      ],
    },
    pa: {
      default:
        "Attention visitors: please remain calm, slow your pace, and use the side exits as directed by security staff.",
      fire: "Emergency notice: smoke or fire has been detected. Please walk calmly to the nearest green exit sign. Do not use elevators.",
    },
    summary: (r) =>
      `${r.severity} ${r.hazard_type.replace(/_/g, " ")} alert at ${r.location_label} (CPI ${r.cpi_score.toFixed(1)}/100). Privacy-redacted snapshot analyzed.`,
    sms: (r) =>
      `[${r.severity}] ${r.hazard_type.replace(/_/g, " ")} CPI ${r.cpi_score.toFixed(1)} at ${r.camera_id} (${r.location_label}). Act immediately.`,
  },
  hi: {
    actions: {
      default: [
        "प्रभावित क्षेत्र में प्रवेश द्वारों से आने वाली भीड़ को तुरंत रोकें।",
        "दबाव कम करने के लिए वैकल्पिक निकास द्वार तुरंत खोलें।",
        "सुरक्षा कर्मियों को मेगाफोन के साथ शांत और नियंत्रित मार्गदर्शन के लिए तैनात करें।",
        "मेडिकल टीम को अलर्ट पर रखें और एम्बुलेंस मार्ग खाली रखें।",
      ],
      fire: [
        "संबंधित कॉरिडोर का फायर अलार्म सक्रिय करें और बिजली आपूर्ति बंद करें।",
        "लोगों को धुएं से मुक्त विपरीत निकास द्वार से बाहर निकालें; लिफ्ट का उपयोग न करें।",
        "सुरक्षित होने पर ही प्रशिक्षित कर्मियों को अग्निशामक यंत्र के साथ भेजें।",
        "फायर एवं रेस्क्यू टीम को तुरंत लोकेशन टैग के साथ सूचना दें।",
      ],
    },
    pa: {
      default:
        "कृपया ध्यान दें: शांत रहें, अपनी गति धीमी रखें और सुरक्षा कर्मचारियों के निर्देशानुसार साइड निकास द्वार का उपयोग करें।",
      fire: "आपातकालीन सूचना: धुआं या आग पाई गई है। कृपया निकटतम हरे निकास संकेत की ओर शांत होकर जाएं। लिफ्ट का उपयोग न करें।",
    },
    summary: (r) =>
      `${r.location_label} पर ${r.severity} स्तर का ${r.hazard_type.replace(/_/g, " ")} अलर्ट (CPI ${r.cpi_score.toFixed(1)}/100)।`,
    sms: (r) =>
      `[${r.severity}] ${r.camera_id} (${r.location_label}) पर ${r.hazard_type} CPI ${r.cpi_score.toFixed(1)}। तुरंत कार्रवाई करें।`,
  },
  ta: {
    actions: {
      default: [
        "பாதிக்கப்பட்ட பகுதியில் உள்நுழைவு நுழைவாயில்களை உடனடியாக நிறுத்தவும்.",
        "கூட்ட அழுத்தத்தை குறைக்க மாற்று வெளியேறும் வாயில்களை திறக்கவும்.",
        "பாதுகாப்புப் பணியாளர்களை அனுப்பி மக்களை அமைதியாக வழிநடத்தவும்.",
        "மருத்துவக் குழுவை தயார் நிலையில் வைத்து அவசர வழித்தடத்தை காலி செய்யவும்.",
      ],
      fire: [
        "பாதிக்கப்பட்ட பகுதியில் தீ எச்சரிக்கையை இயக்கி மின்சாரத்தைத் துண்டிக்கவும்.",
        "புகையில்லாத மாற்று வழிகள் வழியாக வெளியேற்றவும்; மின்தூக்கிகளைப் பயன்படுத்த வேண்டாம்.",
        "பாதுகாப்பாக இருந்தால் மட்டுமே தீயணைப்புக் குழுவினரை அனுப்பவும்.",
        "தீயணைப்பு மற்றும் மீட்புத் துறைக்கு உடனடியாக தகவல் அளிக்கவும்.",
      ],
    },
    pa: {
      default:
        "பார்வையாளர்களே கவனிக்கவும்: அமைதியாக இருக்கவும், பாதுகாப்புப் பணியாளர்களின் வழிகாட்டுதல்படி பக்கவாட்டு வெளியேறும் வாயில்களைப் பயன்படுத்தவும்.",
      fire: "அவசர அறிவிப்பு: புகை அல்லது தீ கண்டறியப்பட்டுள்ளது. அருகிலுள்ள பச்சை வெளியேறும் அடையாளத்தை நோக்கி அமைதியாக செல்லவும்.",
    },
    summary: (r) =>
      `${r.location_label} பகுதியில் ${r.severity} நிலை ${r.hazard_type.replace(/_/g, " ")} எச்சரிக்கை (CPI ${r.cpi_score.toFixed(1)}/100).`,
    sms: (r) =>
      `[${r.severity}] ${r.camera_id} (${r.location_label}) ${r.hazard_type} CPI ${r.cpi_score.toFixed(1)}. உடனடி நடவடிக்கை எடுக்கவும்.`,
  },
};

export function buildMockPlaybook(req: PlaybookRequest): PlaybookResponse {
  const pack = PLAYBOOK_TRANSLATIONS[req.language] ?? PLAYBOOK_TRANSLATIONS.en;
  const key = req.hazard_type === "fire" || req.hazard_type === "smoke" ? "fire" : "default";
  return {
    hazard_type: req.hazard_type,
    severity: req.severity,
    language: req.language,
    provider_used: "local_offline",
    situation_summary: pack.summary(req),
    immediate_actions: pack.actions[key],
    pa_announcement: pack.pa[key],
    sms_dispatch: pack.sms(req),
    generated_at_utc: new Date().toISOString(),
  };
}
