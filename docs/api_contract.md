# Frozen API & WebSocket Contract (Gate G1)

**Shared Pydantic Source of Truth:** `backend/core/schemas.py`
**Base URL:** `http://localhost:8000`
**WebSocket URL:** `ws://localhost:8000/ws/events`
**Mock Payloads for Prem & Harsha:** `docs/mock_payloads/sample_events.json`

---

## Key Mathematical Contracts

1. **Crowd Pressure Index (Mod 1 — Tarakeshwaran):**
   ```
   CPI(t) = clip(w1*rho_norm + w2*tau_flow + w3*Var_v_norm + w4*S_hat_norm, 0, 100)
   Default weights: w1=35, w2=25, w3=20, w4=20 (all terms normalized to [0, 1])
   Risk bands: 0-39 INFO | 40-69 WARN | 70-84 HIGH | 85-100 CRITICAL
   ```
2. **Temporal Persistence Filter (Mod 2 — Tarakeshwaran):**
   - Trigger only when hazard appears in **`k`-of-`N`** recent frames (default `4` of `6`).
3. **SHA-256 Forensic Hash Chain (Mod 6 — Prem):**
   ```
   H_n = SHA-256(H_{n-1} || SHA-256(frame_red_bytes) || canonical_json(meta) || UTC_ISO)
   Genesis hash H_0 = "0" * 64
   canonical_json = json.dumps(meta, sort_keys=True, separators=(",", ":"))
   ```

---

## REST Endpoints

| Method | Endpoint | Owner | Request / Query | Response Model |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/cameras/register` | **Tarakeshwaran (A)** | `CameraRegisterRequest` | `CameraStatusResponse` |
| `GET` | `/api/cameras` | **Tarakeshwaran (A)** | — | `List[CameraStatusResponse]` |
| `GET` | `/api/cameras/{id}/stream` | **Tarakeshwaran (A)** | `?blur=true&overlays=true` | `multipart/x-mixed-replace` MJPEG |
| `PUT` | `/api/cameras/{id}/zones` | **Tarakeshwaran (A)** | `List[ZonePolygon]` | `CameraConfig` |
| `POST` | `/api/commander/search` | **Tarakeshwaran (A)** | `CommanderSearchRequest` | `CommanderSearchResponse` |
| `POST` | `/api/commander/playbook` | **Tarakeshwaran + Prem** | `PlaybookRequest` | `PlaybookResponse` |
| `GET` | `/api/forensics/audit` | **Prem (B)** | `?limit=50&camera_id=` | `List[AuditRecord]` |
| `POST` | `/api/forensics/verify` | **Prem (B)** | — | `AuditVerifyResponse` |
| `GET` | `/api/forensics/snapshots/{record_id}` | **Prem (B)** | — | `image/jpeg` (redacted ONLY) |
| `GET` | `/api/reports/{incident_id}/pdf` | **Prem (B)** | — | `application/pdf` download |
| `POST` | `/api/simulator/inject` | **Prem (B)** | `SimulatorInjectRequest` | `{"status":"ok","event_type":...}` |
| `GET` | `/api/telemetry` | **Prem (B)** | — | `TelemetrySnapshot` |

---

## WebSocket Envelope (`WS /ws/events` — 1 Hz)

```json
{
  "event": "metrics | alert | spillover | telemetry | status",
  "timestamp_utc": "2026-12-22T06:45:00Z",
  "payload": { "...matches CrowdMetrics | AlertEvent | TelemetrySnapshot..." }
}
```
