(function () {
  const apiBase = String(window.WATCHAI_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
  const input = document.getElementById("demo-video-upload");
  const statusBadge = document.getElementById("analysis-status-badge");
  const uploadName = document.getElementById("upload-filename");
  const uploadSubtext = document.getElementById("upload-subtext");
  const exportButton = document.getElementById("export-clip-btn");
  const annotatedVideo = document.getElementById("annotated-video");
  const sourceVideo = document.getElementById("source-preview-video");
  const annotatedImage = document.getElementById("hero-img");
  const sourceImage = document.getElementById("hero-raw-img");
  const progress = document.createElement("progress");

  if (!input || !statusBadge || !uploadName || !uploadSubtext || !exportButton) return;

  const state = {
    videoId: null,
    result: null,
    sourceUrl: null,
  };

  progress.max = 100;
  progress.value = 0;
  progress.className = "w-full h-1.5 accent-primary-container";
  progress.setAttribute("aria-label", "Video analysis progress");
  uploadSubtext.parentElement.appendChild(progress);

  function setStatus(label, message, style) {
    statusBadge.textContent = label;
    statusBadge.className = "font-mono text-mono-sm " + style;
    uploadSubtext.textContent = message;
  }

  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = String(value);
  }

  function rememberAuditVideo(videoId) {
    try {
      window.localStorage.setItem("watchai.latest_video_id", String(videoId));
      return true;
    } catch (error) {
      console.error("Could not save the latest video ID for the audit page.", error);
      return false;
    }
  }

  function formatTime(seconds) {
    const value = Number.isFinite(seconds) ? Math.max(0, seconds) : 0;
    return String(Math.floor(value / 60)).padStart(2, "0") + ":" +
      String(Math.floor(value % 60)).padStart(2, "0");
  }

  function findFrame(seconds) {
    const timeline = state.result && state.result.timeline;
    if (!Array.isArray(timeline) || timeline.length === 0) return null;
    let low = 0;
    let high = timeline.length - 1;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (Number(timeline[middle].timestamp_sec || 0) <= seconds) low = middle;
      else high = middle - 1;
    }
    return timeline[low];
  }

  function updateCpiChart(result) {
    const timeline = Array.isArray(result.timeline) ? result.timeline : [];
    const line = document.getElementById("cpi-curve-line");
    const area = document.getElementById("cpi-curve-area");
    const point = document.getElementById("cpi-curve-point");
    const value = document.getElementById("cpi-curve-value");
    const start = document.getElementById("cpi-curve-start");
    const end = document.getElementById("cpi-curve-end");
    if (!line || !area || !point || timeline.length === 0) return;

    const pointCount = Math.min(60, timeline.length);
    const points = [];
    for (let index = 0; index < pointCount; index += 1) {
      const sampleIndex = Math.round((index * (timeline.length - 1)) / Math.max(1, pointCount - 1));
      const score = Math.max(0, Math.min(100, Number(timeline[sampleIndex].cpi_score || 0)));
      const x = 38 + (index * 512) / Math.max(1, pointCount - 1);
      const y = 132 - (score * 104) / 85;
      points.push(x.toFixed(1) + "," + y.toFixed(1));
    }

    line.setAttribute("points", points.join(" "));
    area.setAttribute("points", points.join(" ") + " 550,132 38,132");
    const last = points[points.length - 1].split(",");
    point.setAttribute("cx", last[0]);
    point.setAttribute("cy", last[1]);
    if (value) {
      value.textContent = Number((result.summary_metrics || {}).max_cpi || 0).toFixed(1);
      value.setAttribute("x", String(Math.max(38, Number(last[0]) - 26)));
      value.setAttribute("y", String(Math.max(14, Number(last[1]) - 8)));
    }
    if (start) start.textContent = "00:00";
    if (end) end.textContent = formatTime(result.duration_seconds || 0);
  }

  function syncFrameReadout() {
    if (!annotatedVideo || !state.result) return;
    const currentTime = annotatedVideo.currentTime || 0;
    const duration = Number.isFinite(annotatedVideo.duration) ? annotatedVideo.duration : 0;
    const frame = findFrame(currentTime);
    const total = state.result.processed_frames || state.result.total_frames || 0;
    const fps = Number(state.result.fps) || 1;
    const frameNumber = Math.min(total, Math.floor(currentTime * fps) + 1);
    const scrubber = document.getElementById("video-scrubber");

    if (scrubber && duration > 0) {
      scrubber.value = String(Math.round((currentTime / duration) * 100));
    }
    setText("frame-counter-badge", "FRAME " + String(frameNumber).padStart(4, "0") + " / " + total);
    setText("video-timecode", formatTime(currentTime) + " / " + formatTime(duration));
    if (frame) {
      const warningNames = (frame.alerts || []).map(function (alert) {
        return String(alert.hazard_type || "").replace(/_/g, " ");
      });
      setText(
        "frame-telemetry-readout",
        frame.people_count + " people | " +
          Number(frame.density_rho_per_m2 || 0).toFixed(2) + " p/m2 | CPI " +
          Number(frame.cpi_score || 0).toFixed(1) +
          (warningNames.length ? " | WARNING: " + warningNames.join(", ") : "")
      );
    }
  }

  function buildHazardRows(result) {
    const rows = document.getElementById("dispatch-rows");
    const alerts = Array.isArray(result.alerts) ? result.alerts : [];
    if (!rows) return;
    rows.replaceChildren();
    setText("stat-hazards", alerts.length + (alerts.length === 1 ? " warning" : " warnings"));
    setText("dispatch-count", alerts.length + (alerts.length === 1 ? " WARNING" : " WARNINGS"));

    if (alerts.length === 0) {
      const empty = document.createElement("div");
      empty.className = "py-gutter-md font-body text-body-sm text-on-surface-variant";
      empty.textContent = "No hazards were detected in this video.";
      rows.appendChild(empty);
      return;
    }

    alerts.forEach(function (alert) {
      const type = String(alert.hazard_type || "hazard").replace(/_/g, " ");
      const timestamp = String(alert.timestamp_utc || "").slice(11, 19) || " - ";
      const severity = String(alert.severity || "WARN");
      const row = document.createElement("div");
      row.className = "dispatch-row py-gutter-sm grid grid-cols-12 items-center gap-gutter-md";
      row.dataset.search = (type + " " + (alert.summary || "")).toLowerCase();

      const severityCell = document.createElement("div");
      severityCell.className = "col-span-2 flex items-center gap-gutter-sm";
      const severityLabel = document.createElement("span");
      severityLabel.className = "font-mono text-mono-sm " +
        (severity === "CRITICAL" ? "text-error" : "text-secondary");
      severityLabel.textContent = severity;
      const timeLabel = document.createElement("span");
      timeLabel.className = "font-mono text-mono-sm text-on-surface-variant tabular-nums";
      timeLabel.textContent = timestamp;
      severityCell.append(severityLabel, timeLabel);

      const title = document.createElement("span");
      title.className = "col-span-2 font-title text-title-sm text-on-surface capitalize";
      title.textContent = type;
      const description = document.createElement("span");
      description.className = "col-span-5 font-body text-body-sm text-on-surface-variant";
      description.textContent = alert.summary || type + " detected";

      const actions = document.createElement("div");
      actions.className = "col-span-3 flex items-center justify-end gap-gutter-md";
      const jump = document.createElement("button");
      jump.type = "button";
      jump.className = "font-label text-label-md text-on-surface hover:underline";
      jump.textContent = "Jump";
      jump.addEventListener("click", function () {
        const matchingFrame = (result.timeline || []).find(function (frame) {
          return (frame.alerts || []).some(function (item) {
            return item.alert_id === alert.alert_id;
          });
        });
        if (matchingFrame && annotatedVideo) {
          annotatedVideo.currentTime = Number(matchingFrame.timestamp_sec || 0);
          annotatedVideo.play().catch(function () {});
        }
      });
      actions.appendChild(jump);
      row.append(severityCell, title, description, actions);
      rows.appendChild(row);
    });
  }

  function showResult(result) {
    state.result = result;
    const auditStorageWarning = rememberAuditVideo(result.video_id)
      ? ""
      : " Browser storage is unavailable, so the Audit page may not find this upload.";
    const summary = result.summary_metrics || {};
    const hazards = Array.isArray(result.alerts) ? result.alerts : [];
    const annotatedUrl = apiBase + (result.annotated_video_url ||
      "/api/videos/" + encodeURIComponent(result.video_id) + "/annotated");

    setText("hero-headline", result.filename + " analyzed.");
    setText("hero-summary", result.summary || "Every frame has been analyzed and annotated.");
    setText("hero-eyebrow", "VIDEO DEMO | " + result.filename);
    setText("hero-peak-people", summary.peak_people_count || 0);
    setText("hero-cpi", Number(summary.max_cpi || 0).toFixed(1));
    setText("hero-density", Number(summary.peak_density_per_m2 || 0).toFixed(2) + " p/m2");
    setText("hero-hazards", summary.alert_count || 0);
    setText("stat-frames", (result.processed_frames || 0) + " / " +
      (result.total_frames || result.processed_frames || 0));
    setText("stat-peak-people", summary.peak_people_count || 0);
    setText("hero-stream-spec", (result.fps || 0) + " FPS | " +
      formatTime(result.duration_seconds || 0) + " | ALL FRAMES ANALYZED");

    if (annotatedVideo) {
      annotatedVideo.src = annotatedUrl;
      annotatedVideo.hidden = false;
      annotatedVideo.load();
    }
    if (annotatedImage) annotatedImage.hidden = true;
    const heatmap = document.getElementById("hero-heatmap");
    if (heatmap) heatmap.hidden = true;
    if (sourceVideo && state.sourceUrl) {
      sourceVideo.src = state.sourceUrl;
      sourceVideo.hidden = false;
      sourceVideo.load();
    }
    if (sourceImage) sourceImage.hidden = true;

    const hazardPill = document.getElementById("hero-hazard-pill");
    const hazardLabel = document.getElementById("hero-hazard-label");
    if (hazardPill && hazardLabel && hazards.length) {
      hazardPill.hidden = false;
      hazardLabel.textContent = hazards[0].hazard_type.replace(/_/g, " ") +
        " | " + hazards[0].severity;
    } else if (hazardPill) {
      hazardPill.hidden = true;
    }

    buildHazardRows(result);
    updateCpiChart(result);
    progress.value = 100;
    setStatus(
      "COMPLETE",
      "Annotated video ready. Every frame includes the analysis overlay." + auditStorageWarning,
      "text-success"
    );
    exportButton.disabled = false;
    syncFrameReadout();
  }

  async function pollJob(videoId) {
    while (true) {
      const response = await fetch(apiBase + "/api/videos/" + encodeURIComponent(videoId));
      const job = await response.json();
      if (!response.ok) throw new Error(job.detail || "Could not read video analysis status.");

      progress.value = Number(job.progress || 0);
      setStatus(
        String(job.status || "PROCESSING").toUpperCase(),
        job.message || "Analyzing every frame locally.",
        job.status === "error" ? "text-error" : "text-secondary"
      );
      if (job.status === "completed" && job.result) {
        showResult(job.result);
        return;
      }
      if (job.status === "error") throw new Error(job.message || "Video analysis failed.");
      await new Promise(function (resolve) { window.setTimeout(resolve, 1000); });
    }
  }

  input.addEventListener("change", async function () {
    const file = input.files && input.files[0];
    if (!file) return;
    if (file.size > 200 * 1024 * 1024) {
      setStatus("UPLOAD ERROR", "This demo accepts videos up to 200 MB.", "text-error");
      return;
    }
    if (state.sourceUrl) URL.revokeObjectURL(state.sourceUrl);
    state.sourceUrl = URL.createObjectURL(file);
    state.videoId = null;
    state.result = null;
    progress.value = 0;
    exportButton.disabled = true;
    input.disabled = true;
    uploadName.textContent = file.name;
    setStatus("UPLOADING", "Uploading video to the local analysis backend...", "text-secondary");

    try {
      const body = new FormData();
      body.append("file", file);
      const response = await fetch(apiBase + "/api/videos/upload", {
        method: "POST",
        body: body,
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Video upload failed.");
      state.videoId = payload.video_id;
      rememberAuditVideo(state.videoId);
      await pollJob(state.videoId);
    } catch (error) {
      const message = error instanceof TypeError && error.message === "Failed to fetch"
        ? "Cannot reach the local analysis API at " + apiBase +
          ". Start the backend with the README command, then retry."
        : error instanceof Error ? error.message : "Could not analyze the video.";
      setStatus(
        "ANALYSIS ERROR",
        message,
        "text-error"
      );
    } finally {
      input.disabled = false;
    }
  });

  exportButton.addEventListener("click", function (event) {
    if (!state.result) {
      event.preventDefault();
      return;
    }
    event.preventDefault();
    const link = document.createElement("a");
    link.href = apiBase + (state.result.annotated_video_url ||
      "/api/videos/" + encodeURIComponent(state.result.video_id) + "/annotated");
    link.download = state.result.video_id + "-annotated.mp4";
    document.body.appendChild(link);
    link.click();
    link.remove();
  });

  const scrubber = document.getElementById("video-scrubber");
  if (scrubber && annotatedVideo) {
    scrubber.addEventListener("input", function () {
      if (annotatedVideo.duration > 0) {
        annotatedVideo.currentTime = (Number(scrubber.value) / 100) * annotatedVideo.duration;
        syncFrameReadout();
      }
    });
  }

  if (annotatedVideo) {
    annotatedVideo.addEventListener("timeupdate", syncFrameReadout);
    annotatedVideo.addEventListener("loadedmetadata", syncFrameReadout);
  }

  const playButton = document.getElementById("demo-play-pause-btn");
  const playIcon = document.getElementById("play-pause-icon");
  if (playButton && annotatedVideo) {
    playButton.addEventListener("click", function () {
      if (annotatedVideo.paused) annotatedVideo.play().catch(function () {});
      else annotatedVideo.pause();
    });
    annotatedVideo.addEventListener("play", function () {
      if (playIcon) playIcon.textContent = "pause";
    });
    annotatedVideo.addEventListener("pause", function () {
      if (playIcon) playIcon.textContent = "play_arrow";
    });
  }
})();
