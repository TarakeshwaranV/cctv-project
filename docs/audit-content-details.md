# Audit Content Details

This document describes a proposed export format for recorded-video analysis demos. The export should make the findings easy to review while preserving enough detail to inspect how each result was produced.

## Recommended Export Bundle

Provide four related outputs:

1. **PDF report** - human-readable summary, charts, event timeline, and selected evidence frames.
2. **Annotated video** - analyzed footage with timestamp, frame number, people/density estimate, CPI, zones, and hazard overlays.
3. **CSV files** - frame-level measurements and a separate event table for spreadsheet analysis.
4. **JSON audit record** - complete structured results, configuration, model information, and integrity metadata.

All outputs should share an analysis ID. Event IDs and evidence-frame IDs should link records across the PDF, video, CSV, and JSON.

## PDF Report

### Cover and Summary

- Analysis ID and report generation time
- Original video file name, size, duration, and optional camera/site label
- Analysis status: complete, incomplete, or failed
- Total frames analyzed, frame sampling interval, and processing duration
- Short summary, marked as AI-generated when applicable
- Headline findings:
  - Peak estimated people count and timestamp
  - Peak density estimate and timestamp, with units
  - Peak CPI score, severity, and timestamp
  - Confirmed hazard totals by type
  - Time spent in each CPI severity band

Label detector-derived people counts and density as **estimates** unless the measurement is calibrated and validated for the scene.

### Charts

- CPI over time with severity thresholds
- Estimated people count and density over time
- Hazard intervals shown against the same video timeline
- Optional zone-level occupancy or density summaries
- Optional processing performance summary, such as average analysis FPS

Show the underlying values and units alongside charts. Explain whether density is calibrated using a known scene area or is only a relative estimate.

### Event Timeline

Include one row per event with:

| Field | Description |
|---|---|
| Event ID | Stable ID referenced by all evidence and exports |
| Hazard | Hazard type, such as fire, smoke, fall, or blocked exit |
| Status | Candidate, confirmed, cleared, or unresolved |
| Times | First indication, confirmation, peak, and end/last observation |
| Severity | INFO, WARN, HIGH, or CRITICAL |
| Confidence | Detector confidence, separate from severity |
| Context | CPI and estimated people count near the event |
| Location | Camera and zone, if known |
| Evidence | Evidence-frame IDs and annotated-video time range |

Show candidate events separately from confirmed events so the report does not imply that every early indication is a confirmed hazard.

### Evidence Frames

Include a timestamped frame strip for an at-a-glance overview and larger frames for significant events. For each selected frame, show:

- Evidence-frame ID, source frame index, and video timestamp
- Hazard label and status, if applicable
- Severity and confidence, if applicable
- Redacted visual evidence with detector boxes, zones, and anonymous track IDs
- Relevant CPI, estimated people count, and density estimate

For each confirmed hazard, prefer a sequence of evidence frames: first indication, confirmation, peak evidence, and clearance or last observation. This makes changes over time reviewable instead of relying on one screenshot.

## Annotated Video

Each analyzed frame may display:

- Video timestamp and source frame number
- Estimated people count and density estimate
- CPI score and severity color
- Anonymous person/track IDs and detection boxes
- Configured zones, boundaries, and exits
- Hazard boxes or polygons
- A concise warning label, for example: `SMOKE - HIGH - 00:01:24.500`

Keep warnings legible without covering the evidence. Use a consistent legend for colors and symbols. If frames are skipped during analysis, make the sampling behavior clear in the report and audit data; do not imply that every source frame was evaluated.

## CSV Exports

Use separate files or clearly separated tables:

### Frame measurements

Suggested columns:

- `analysis_id`
- `frame_index`
- `video_time_ms`
- `people_count_estimate`
- `density_estimate_per_m2`
- `cpi_score`
- `cpi_severity`
- `analyzed`
- `evidence_frame_id`

### Hazard events

Suggested columns:

- `analysis_id`
- `event_id`
- `hazard_type`
- `status`
- `first_indication_ms`
- `confirmed_at_ms`
- `peak_at_ms`
- `ended_at_ms`
- `severity`
- `confidence`
- `zone_id`
- `camera_id`
- `evidence_frame_ids`

Document units, missing-value conventions, timestamp origin, and coordinate format with the export.

## JSON Audit Record

The JSON record should include all report data plus machine-readable evidence and execution details. A frame-level example:

```json
{
  "analysis_id": "AN-2026-0001",
  "frame_index": 421,
  "video_time_ms": 84500,
  "people_count_estimate": 32,
  "density_estimate_per_m2": 1.8,
  "cpi_score": 54.2,
  "cpi_severity": "WARN",
  "hazards": [
    {
      "event_id": "EV-008",
      "type": "smoke",
      "status": "candidate",
      "confidence": 0.81,
      "bbox_xyxy": [412, 96, 560, 281],
      "evidence_frame_id": "F0421"
    }
  ]
}
```

Document bounding-box coordinates as pixel coordinates in `[x_min, y_min, x_max, y_max]` order relative to the original frame dimensions. Include dimensions so the coordinates can be interpreted correctly.

## Execution and Provenance

Record:

- Analysis ID and processing start/end timestamps
- Original file name, byte size, duration, frame rate, resolution, and cryptographic hash
- Application version or source revision
- Detection and pose model names/versions and model-file hashes when available
- Active thresholds, CPI weights, persistence settings, and frame sampling settings
- Device used (CPU/GPU), precision mode, and any CUDA-to-CPU fallback
- Frames expected, analyzed, skipped, or failed
- Warnings, processing errors, and incomplete pipeline stages
- Time taken and throughput, clearly distinguished from model accuracy

Configuration and model details help explain or reproduce results. Avoid including API keys, credentials, or other secrets in any export.

## Integrity and Audit Trail

For the original video and generated outputs, record cryptographic hashes and the hash algorithm. Include hashes for the PDF, annotated video, JSON, CSV files, and evidence images when they are generated.

If a hash chain is used, document:

- Hash algorithm and canonical serialization format
- Fields included in each record
- Previous-record hash and current-record hash
- Chain verification result and verification time

A matching hash can show that a file or record has not changed since it was hashed. It does not prove that a detector's conclusion is accurate.

## Design and Interpretation Notes

- Keep the PDF concise; put exhaustive frame-level detail in CSV and JSON.
- Link every report finding to event IDs and evidence-frame IDs.
- Keep detector confidence separate from severity.
- Distinguish candidate detections from confirmed hazards.
- State when data is missing, estimates are uncalibrated, or analysis is incomplete.
- Use a consistent video-relative time base for event timing; optionally include UTC processing timestamps separately.
- Store only redacted evidence frames in exports if the product's privacy policy requires redaction.
