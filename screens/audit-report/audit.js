(function () {
  const apiBase = String(window.WATCHAI_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
  const report = document.getElementById("audit-report-content");
  const statusBar = document.getElementById("export-status-bar");
  const statusText = document.getElementById("export-status-text");
  const integrityBadge = document.getElementById("audit-integrity-badge");
  const exportButtons = Array.from(document.querySelectorAll(".bundle-export-btn"));
  const verifyButton = document.getElementById("verify-chain-btn");

  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = String(value);
  }

  function setStatus(message, badge) {
    if (statusText) statusText.textContent = message;
    if (integrityBadge) integrityBadge.textContent = badge;
    if (statusBar) statusBar.hidden = false;
  }

  function formatTime(seconds) {
    const value = Number.isFinite(Number(seconds)) ? Math.max(0, Number(seconds)) : 0;
    return String(Math.floor(value / 60)).padStart(2, "0") + ":" +
      String(Math.floor(value % 60)).padStart(2, "0");
  }

  function csvCell(value) {
    return '"' + String(value == null ? "" : value).replace(/"/g, '""') + '"';
  }

  function replaceReportText(reportReference, filename) {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let node = walker.nextNode();
    while (node) {
      if (!node.parentElement || !node.parentElement.closest("script,style")) {
        node.nodeValue = node.nodeValue
          .replace(/AN-2026-0001/g, reportReference)
          .replace(/Berth 09 Shift Egress/gi, filename)
          .replace(/BERTH-09/g, "VIDEO UPLOAD");
      }
      node = walker.nextNode();
    }
  }

  function downsample(timeline, maxPoints) {
    if (timeline.length <= maxPoints) return timeline;
    const samples = [];
    for (let index = 0; index < maxPoints; index += 1) {
      const sourceIndex = Math.round((index * (timeline.length - 1)) / (maxPoints - 1));
      samples.push(timeline[sourceIndex]);
    }
    return samples;
  }

  function chartX(index, count) {
    return 32 + (index * 416) / Math.max(1, count - 1);
  }

  function chartTimeX(frame, duration) {
    const ratio = duration > 0
      ? Math.max(0, Math.min(1, Number(frame.timestamp_sec || 0) / duration))
      : 0;
    return 32 + ratio * 416;
  }

  function cpiY(score) {
    const value = Math.max(0, Math.min(100, score));
    if (value <= 40) return 112 - value * 0.9;
    if (value <= 70) return 76 - (value - 40) * (34 / 30);
    if (value <= 85) return 42 - (value - 70) * (22 / 15);
    return 20 - (value - 85) * (10 / 15);
  }

  function updateCharts(timeline, duration) {
    const samples = downsample(timeline, 60);
    if (!samples.length) return;

    const cpiLine = document.getElementById("audit-cpi-line");
    const cpiPoint = document.getElementById("audit-cpi-point");
    const cpiValue = document.getElementById("audit-cpi-value");
    const peopleLine = document.getElementById("audit-people-line");
    const peopleArea = document.getElementById("audit-people-area");
    const peoplePoint = document.getElementById("audit-people-point");
    const peopleValue = document.getElementById("audit-people-value");
    const peakCpiFrame = timeline.reduce(function (peak, frame) {
      return Number(frame.cpi_score || 0) > Number(peak.cpi_score || 0) ? frame : peak;
    }, timeline[0]);
    const peakPeopleFrame = timeline.reduce(function (peak, frame) {
      return Number(frame.people_count || 0) > Number(peak.people_count || 0) ? frame : peak;
    }, timeline[0]);
    const peopleScale = Math.max(50, Math.ceil(Number(peakPeopleFrame.people_count || 0) / 50) * 50);

    const cpiPoints = samples.map(function (frame, index) {
      return chartX(index, samples.length).toFixed(1) + "," +
        cpiY(Number(frame.cpi_score || 0)).toFixed(1);
    });
    const peoplePoints = samples.map(function (frame, index) {
      const y = 112 - (Number(frame.people_count || 0) / peopleScale) * 90;
      return chartX(index, samples.length).toFixed(1) + "," + y.toFixed(1);
    });

    if (cpiLine) cpiLine.setAttribute("points", cpiPoints.join(" "));
    if (cpiPoint) {
      cpiPoint.setAttribute("cx", chartTimeX(peakCpiFrame, duration).toFixed(1));
      cpiPoint.setAttribute("cy", cpiY(Number(peakCpiFrame.cpi_score || 0)).toFixed(1));
    }
    if (cpiValue) {
      const x = chartTimeX(peakCpiFrame, duration);
      const y = cpiY(Number(peakCpiFrame.cpi_score || 0));
      cpiValue.textContent = Number(peakCpiFrame.cpi_score || 0).toFixed(1);
      cpiValue.setAttribute("x", String(Math.max(34, Math.min(420, x - 18))));
      cpiValue.setAttribute("y", String(Math.max(14, y - 7)));
    }

    if (peopleLine) peopleLine.setAttribute("points", peoplePoints.join(" "));
    if (peopleArea) peopleArea.setAttribute("points", peoplePoints.join(" ") + " 448,112 32,112");
    if (peoplePoint) {
      peoplePoint.setAttribute("cx", chartTimeX(peakPeopleFrame, duration).toFixed(1));
      peoplePoint.setAttribute(
        "cy",
        String(112 - (Number(peakPeopleFrame.people_count || 0) / peopleScale) * 90)
      );
    }
    if (peopleValue) {
      const x = chartTimeX(peakPeopleFrame, duration);
      const y = 112 - (Number(peakPeopleFrame.people_count || 0) / peopleScale) * 90;
      peopleValue.textContent = String(peakPeopleFrame.people_count || 0);
      peopleValue.setAttribute("x", String(Math.max(34, Math.min(420, x - 18))));
      peopleValue.setAttribute("y", String(Math.max(14, y - 7)));
    }
    setText("audit-people-max-label", String(peopleScale));
    setText("audit-people-mid-label", String(peopleScale / 2));

    const labels = [
      ["audit-cpi-start", "audit-people-start", "00:00"],
      ["audit-cpi-middle", "audit-people-middle", formatTime(duration / 2)],
      ["audit-cpi-end", "audit-people-end", formatTime(duration)]
    ];
    labels.forEach(function (entry) {
      setText(entry[0], entry[2]);
      setText(entry[1], entry[2]);
    });
    setText("audit-cpi-thresholds", "Warn 40 · High 70 · Crit 85");
    setText("audit-people-peak-caption", "Peak " +
      String(peakPeopleFrame.people_count || 0) + " · " +
      Number(peakPeopleFrame.density_rho_per_m2 || 0).toFixed(2) + " / m²");
  }

  function frameForAlert(alert, timeline) {
    return timeline.find(function (frame) {
      return Array.isArray(frame.alerts) && frame.alerts.some(function (item) {
        return item.alert_id === alert.alert_id;
      });
    });
  }

  function renderEvents(alerts, timeline) {
    const body = document.getElementById("audit-event-rows");
    if (!body) return;
    body.replaceChildren();

    const ordered = alerts.slice().sort(function (left, right) {
      const leftFrame = frameForAlert(left, timeline);
      const rightFrame = frameForAlert(right, timeline);
      return Number(leftFrame && leftFrame.timestamp_sec || 0) -
        Number(rightFrame && rightFrame.timestamp_sec || 0);
    });
    if (!ordered.length) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 7;
      cell.className = "py-gutter-sm px-gutter-sm font-body text-body-sm text-on-surface-variant";
      cell.textContent = "No hazards were detected in this video.";
      row.appendChild(cell);
      body.appendChild(row);
      return;
    }

    ordered.forEach(function (alert, index) {
      const frame = frameForAlert(alert, timeline);
      const seconds = Number(frame && frame.timestamp_sec || 0);
      const severity = String(alert.severity || "INFO").toUpperCase();
      const severityClass = severity === "CRITICAL" ? "text-error" :
        severity === "HIGH" ? "text-secondary" : "text-on-surface-variant";
      const row = document.createElement("tr");
      const values = [
        ["py-gutter-sm px-gutter-sm font-mono text-mono-sm text-on-surface", "EV-" + String(index + 1).padStart(3, "0")],
        ["py-gutter-sm px-gutter-sm font-title text-title-sm text-on-surface capitalize", String(alert.hazard_type || "Hazard").replace(/_/g, " ")],
        ["py-gutter-sm px-gutter-sm font-label text-label-md text-on-surface-variant", "Detected"],
        ["py-gutter-sm px-gutter-sm font-mono text-mono-sm text-on-surface-variant tabular-nums", formatTime(seconds)],
        ["py-gutter-sm px-gutter-sm font-label text-label-md " + severityClass, severity],
        ["py-gutter-sm px-gutter-sm font-mono text-mono-sm tabular-nums", Math.round(Number(alert.confidence || 0) * 100) + "%"],
        ["py-gutter-sm px-gutter-sm font-body text-body-sm text-on-surface-variant", alert.summary || "Hazard detected in the uploaded video."]
      ];
      values.forEach(function (value) {
        const cell = document.createElement("td");
        cell.className = value[0];
        cell.textContent = value[1];
        row.appendChild(cell);
      });
      body.appendChild(row);
    });
  }

  function renderEvidence(timeline, apiBase) {
    const frames = timeline.filter(function (frame) { return Boolean(frame.frame_url); });
    const images = Array.from(document.querySelectorAll('main img[alt^="00:"]'));
    const cards = images.map(function (image) {
      return { image: image, card: image.closest("div.border.border-outline-variant.bg-surface") };
    }).filter(function (item) { return Boolean(item.card); });
    cards.forEach(function (item) { item.card.hidden = true; });
    if (!frames.length) {
      setText("audit-evidence-note", "No preview frames were saved for this video.");
      return;
    }

    const selected = [];
    const count = Math.min(cards.length, frames.length);
    for (let index = 0; index < count; index += 1) {
      selected.push(frames[Math.round((index * (frames.length - 1)) / Math.max(1, count - 1))]);
    }
    selected.forEach(function (frame, index) {
      const item = cards[index];
      const time = formatTime(frame.timestamp_sec);
      const alert = Array.isArray(frame.alerts) && frame.alerts.length ? frame.alerts[0] : null;
      item.card.hidden = false;
      item.image.src = apiBase + frame.frame_url;
      item.image.alt = time + " analysis frame";
      const label = item.card.querySelector(".font-label.text-label-md");
      const detail = item.card.querySelector(".font-body.text-body-sm.text-on-surface-variant");
      if (label) label.textContent = time + (alert ? " · " + String(alert.hazard_type).replace(/_/g, " ") : " · Frame review");
      if (detail) {
        detail.textContent = (alert ? String(alert.severity || "INFO") + " · " : "") +
          Number(frame.people_count || 0) + " people · CPI " +
          Number(frame.cpi_score || 0).toFixed(1) + " · " +
          Number(frame.density_rho_per_m2 || 0).toFixed(2) + " / m²";
      }
    });
    setText("audit-evidence-note", frames.length + " annotated preview frame" +
      (frames.length === 1 ? "" : "s") + " available.");
  }

  function render(result, videoId) {
    window.WATCHAI_AUDIT_RESULT = result;
    const timeline = Array.isArray(result.timeline) ? result.timeline : [];
    const alerts = Array.isArray(result.alerts) ? result.alerts : [];
    const metrics = result.summary_metrics || {};
    const duration = Number(result.duration_seconds || (timeline.length ? timeline[timeline.length - 1].timestamp_sec : 0));
    const processed = Number(result.processed_frames || timeline.length);
    const total = Number(result.total_frames || processed);
    const coverage = total > 0 ? Math.min(100, Math.round((processed / total) * 100)) : 100;
    const peakPeople = Number(metrics.peak_people_count || 0);
    const peakDensity = Number(metrics.peak_density_per_m2 || 0);
    const peakCpi = Number(metrics.max_cpi || 0);
    const reportReference = "AN-" + videoId.slice(0, 8).toUpperCase();
    const filename = String(result.filename || "Uploaded video");
    const peakPeopleFrame = timeline.reduce(function (peak, frame) {
      return Number(frame.people_count || 0) > Number(peak.people_count || 0) ? frame : peak;
    }, timeline[0] || {});
    const severity = peakCpi >= 85 ? "CRITICAL" : peakCpi >= 70 ? "HIGH" : peakCpi >= 40 ? "WARN" : "INFO";
    const hazardCounts = {};
    alerts.forEach(function (alert) {
      const label = String(alert.hazard_type || "hazard").replace(/_/g, " ");
      hazardCounts[label] = (hazardCounts[label] || 0) + 1;
    });
    const hazardBreakdown = Object.keys(hazardCounts).map(function (label) {
      return label + " " + hazardCounts[label];
    }).join(" · ") || "No hazards detected";

    let warnSeconds = 0;
    let highSeconds = 0;
    const secondsPerFrame = Number(result.fps) > 0 ? 1 / Number(result.fps) :
      (timeline.length ? duration / timeline.length : 0);
    timeline.forEach(function (frame) {
      const level = String(frame.risk_level || "").toUpperCase();
      if (level === "WARN") warnSeconds += secondsPerFrame;
      else if (level === "HIGH" || level === "CRITICAL") highSeconds += secondsPerFrame;
    });
    const elevatedSeconds = Math.round(warnSeconds + highSeconds);

    replaceReportText(reportReference, filename);
    document.title = filename + " — Analysis Audit Report";
    setText("audit-video-title", filename + " — Safety Audit");
    setText("audit-video-subtitle", "Local video upload · Frame-by-frame analysis");
    setText("audit-status-badge", "COMPLETE");
    setText("audit-reference", "Ref: " + reportReference);
    setText("audit-generated-at", "Generated " + new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC");
    setText("audit-recording-value", formatTime(duration) + " · " + processed + " frames");
    setText("audit-recording-detail", filename);
    setText("audit-coverage-value", coverage + "% reviewed");
    setText("audit-coverage-detail", processed + " of " + total + " frames analyzed");
    setText("audit-area-value", "Local video upload");
    setText("audit-area-detail", "Zone calibration not supplied");
    setText("audit-package-reference", reportReference);
    setText("audit-summary", result.summary || "Video analysis completed.");
    setText("audit-peak-people", String(peakPeople));
    setText("audit-peak-people-time", "at " + formatTime(peakPeopleFrame.timestamp_sec || 0));
    setText("audit-peak-density", peakDensity.toFixed(2) + " / m²");
    setText("audit-density-note", "Peak estimate · uncalibrated zone");
    setText("audit-peak-cpi", peakCpi.toFixed(1) + " · " + severity);
    setText("audit-cpi-note", "Critical threshold at 85");
    setText("audit-event-count", String(alerts.length));
    setText("audit-event-breakdown", hazardBreakdown);
    setText("audit-elevated-time", elevatedSeconds + "s total");
    setText("audit-elevated-detail", Math.round(warnSeconds) + "s Warn · " + Math.round(highSeconds) + "s High/Critical");
    setText("audit-estimate-note", "People counts and density are automated estimates; zone calibration was not supplied with this upload.");
    setText("audit-setting-recording", filename + " (" + formatTime(duration) + ")");
    setText("audit-setting-zone", "Not configured for uploaded video");
    setText("audit-setting-coverage", coverage + "% of readable frames reviewed");
    setText("audit-setting-frames", processed + " frames · " + Number(result.fps || 0).toFixed(2) + " FPS");
    setText("audit-evidence-heading", "4. Key Visual Evidence");
    setText("audit-evidence-note", "Loading annotated preview frames...");

    updateCharts(timeline, duration);
    renderEvents(alerts, timeline);
    renderEvidence(timeline, apiBase);
    if (report) {
      report.hidden = false;
      report.classList.remove("hidden");
    }
    exportButtons.forEach(function (button) { button.disabled = false; });
    if (verifyButton) verifyButton.disabled = false;
    setStatus("Report populated from the uploaded video analysis.", "ANALYSIS · UNSIGNED");
  }

  function showUnavailable(message) {
    if (report) {
      report.hidden = true;
      report.classList.add("hidden");
    }
    exportButtons.forEach(function (button) { button.disabled = true; });
    if (verifyButton) verifyButton.disabled = true;
    setStatus(message, "REPORT UNAVAILABLE");
  }

  function downloadCsv(result) {
    const headers = ["frame_index", "timestamp_sec", "people_count", "density_rho_per_m2", "cpi_score", "risk_level", "hazards"];
    const rows = [headers.map(csvCell).join(",")];
    (result.timeline || []).forEach(function (frame) {
      const hazards = (frame.alerts || []).map(function (alert) { return alert.hazard_type; }).join("|");
      rows.push([
        frame.frame_index,
        frame.timestamp_sec,
        frame.people_count,
        frame.density_rho_per_m2,
        frame.cpi_score,
        frame.risk_level,
        hazards
      ].map(csvCell).join(","));
    });
    const blob = new Blob([rows.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = (result.filename || "video-analysis").replace(/\.[^.]+$/, "") + "-analysis.csv";
    link.click();
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  async function loadReport() {
    const params = new URLSearchParams(window.location.search);
    let videoId = params.get("video_id");
    if (!videoId) {
      try {
        videoId = window.localStorage.getItem("watchai.latest_video_id");
      } catch (error) {
        showUnavailable("Browser storage is unavailable. Return to Video Demo and open Audit from the completed upload.");
        return;
      }
    }
    if (!videoId) {
      showUnavailable("No completed upload found. Return to Video Demo, upload a video, and open Audit after analysis completes.");
      return;
    }

    setStatus("Loading analysis for " + videoId + "...", "LOADING");
    try {
      while (true) {
        const response = await fetch(apiBase + "/api/videos/" + encodeURIComponent(videoId));
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || "Could not load the video analysis.");
        if (payload.status === "completed" && payload.result) {
          render(payload.result, videoId);
          return;
        }
        if (payload.status === "error") throw new Error(payload.message || "Video analysis failed.");
        if (payload.status !== "queued" && payload.status !== "processing") {
          throw new Error("The selected video analysis is not available.");
        }
        setStatus(
          "Analysis " + String(payload.status) + " · " +
            Number(payload.progress || 0) + "% · " +
            Number(payload.processed_frames || 0) + " of " +
            Number(payload.total_frames || 0) + " frames",
          "PROCESSING"
        );
        await new Promise(function (resolve) { window.setTimeout(resolve, 1500); });
      }
    } catch (error) {
      showUnavailable(error instanceof Error ? error.message : "Could not load the video analysis.");
    }
  }

  document.addEventListener("click", function (event) {
    const button = event.target.closest(".bundle-export-btn");
    if (button && !button.disabled) {
      event.preventDefault();
      const action = button.getAttribute("data-bundle");
      if (action === "PDF Audit Report") window.print();
      else if (action === "Annotated Video" && window.WATCHAI_AUDIT_RESULT) {
        const link = document.createElement("a");
        link.href = apiBase + (window.WATCHAI_AUDIT_RESULT.annotated_video_url ||
          "/api/videos/" + encodeURIComponent(window.WATCHAI_AUDIT_RESULT.video_id) + "/annotated");
        link.download = window.WATCHAI_AUDIT_RESULT.video_id + "-annotated.mp4";
        link.click();
      } else if (action === "Spreadsheet Data" && window.WATCHAI_AUDIT_RESULT) {
        downloadCsv(window.WATCHAI_AUDIT_RESULT);
      }
      return;
    }
    if (event.target.closest("#verify-chain-btn")) {
      setStatus("No cryptographic audit signature is attached to this local demo analysis.", "ANALYSIS · UNSIGNED");
    }
  });

  loadReport();
})();
