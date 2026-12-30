(function () {
  "use strict";

  const STORAGE_KEY = "watchai-phase2-workspace-v1";
  const SAMPLE_CAMERAS = [
    { id: "CAM-09", name: "Berth 09", type: "RTSP", uri: "rtsp://example.local/berth-09", enabled: true, privacyBlur: true },
    { id: "CAM-12", name: "Concourse North", type: "HLS", uri: "https://example.local/concourse/index.m3u8", enabled: true, privacyBlur: true },
    { id: "CAM-04", name: "Loading Bay", type: "Webcam", uri: "webcam://0", enabled: false, privacyBlur: true }
  ];
  const SAMPLE_INCIDENTS = [
    { id: "EV-204", type: "Crowd surge", camera: "CAM-09", time: "14:28:10", level: "HIGH", detail: "Pressure increased near the berth exit." },
    { id: "EV-203", type: "Blocked exit", camera: "CAM-12", time: "14:24:52", level: "WARN", detail: "A possible obstruction was detected at Gate E1." },
    { id: "EV-202", type: "Waterlogging", camera: "CAM-04", time: "14:17:06", level: "INFO", detail: "Water anomaly review requested." }
  ];

  function defaultState() {
    return {
      cameras: SAMPLE_CAMERAS.map(camera => ({ ...camera })),
      zones: {},
      reviewedTransfers: [],
      simulationEvents: []
    };
  }

  function loadState() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (!saved) return defaultState();
      const parsed = JSON.parse(saved);
      if (!parsed || typeof parsed !== "object" || !Array.isArray(parsed.cameras)) {
        throw new Error("Saved workspace data has an unexpected format.");
      }
      return {
        cameras: parsed.cameras,
        zones: parsed.zones && typeof parsed.zones === "object" ? parsed.zones : {},
        reviewedTransfers: Array.isArray(parsed.reviewedTransfers) ? parsed.reviewedTransfers : [],
        simulationEvents: Array.isArray(parsed.simulationEvents) ? parsed.simulationEvents : []
      };
    } catch (error) {
      console.error("Could not read WatchAI workspace data.", error);
      return defaultState();
    }
  }

  let state = loadState();
  let toastTimer;

  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      return true;
    } catch (error) {
      console.error("Could not save WatchAI workspace data.", error);
      toast("Browser storage is unavailable. This change only lasts for this tab.");
      return false;
    }
  }

  function toast(message) {
    const node = document.getElementById("toast");
    if (!node) return;
    node.textContent = message;
    node.hidden = false;
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => { node.hidden = true; }, 3200);
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function setText(id, text) {
    const node = document.getElementById(id);
    if (node) node.textContent = text;
  }

  function cameraById(id) {
    return state.cameras.find(camera => camera.id === id);
  }

  function fillCameraSelect(select) {
    if (!select) return;
    const current = select.value;
    select.replaceChildren();
    state.cameras.forEach(camera => {
      const option = document.createElement("option");
      option.value = camera.id;
      option.textContent = camera.name + " (" + camera.id + ")";
      select.appendChild(option);
    });
    if (cameraById(current)) select.value = current;
  }

  function renderMonitoring() {
    const grid = document.getElementById("camera-grid");
    if (!grid) return;
    grid.replaceChildren();
    state.cameras.forEach(camera => {
      const card = element("article", "panel camera-card");
      const title = element("div", "spaced");
      title.append(element("h2", "", camera.name), element("span", "status " + (camera.enabled ? "ok" : "off"), camera.enabled ? "LOCAL DEMO" : "PAUSED"));
      card.appendChild(title);
      const preview = element("div", "camera-preview");
      const previewText = element("div", "", "");
      previewText.appendChild(element("strong", "", camera.enabled ? "Workspace preview" : "Preview paused"));
      previewText.appendChild(element("span", "small", camera.id + " - " + camera.type));
      preview.appendChild(previewText);
      card.appendChild(preview);
      card.appendChild(element("p", "muted small", camera.uri));
      const actions = element("div", "row");
      const toggle = element("button", "secondary", camera.enabled ? "Pause preview" : "Resume preview");
      toggle.type = "button";
      toggle.dataset.monitorToggle = camera.id;
      const privacy = element("button", "secondary", "Privacy blur: " + (camera.privacyBlur ? "On" : "Off"));
      privacy.type = "button";
      privacy.dataset.privacyToggle = camera.id;
      actions.append(toggle, privacy);
      card.appendChild(actions);
      grid.appendChild(card);
    });
    setText("monitor-count", String(state.cameras.length));
  }

  function validSource(type, uri) {
    if (type === "RTSP") return /^rtsps?:\/\/\S+$/i.test(uri);
    if (type === "HLS") return /^https?:\/\/\S+$/i.test(uri);
    if (type === "Webcam") return /^(webcam:\/\/\d+|\d+)$/i.test(uri);
    return false;
  }

  function renderConnections() {
    const body = document.getElementById("connection-rows");
    if (!body) return;
    body.replaceChildren();
    state.cameras.forEach(camera => {
      const row = document.createElement("tr");
      [camera.name, camera.id, camera.type, camera.uri, camera.enabled ? "Configured - preview enabled" : "Configured - preview paused"].forEach(value => {
        row.appendChild(element("td", "", value));
      });
      const actionCell = document.createElement("td");
      const remove = element("button", "danger", "Remove");
      remove.type = "button";
      remove.dataset.removeCamera = camera.id;
      actionCell.appendChild(remove);
      row.appendChild(actionCell);
      body.appendChild(row);
    });
    setText("connection-count", String(state.cameras.length));
  }

  function renderZoneCanvas() {
    const canvas = document.getElementById("zone-canvas");
    const count = document.getElementById("zone-point-count");
    if (!canvas || !count) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      toast("This browser could not create the zone drawing canvas.");
      return;
    }
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#102537";
    ctx.fillRect(0, 0, width, height);
    ctx.strokeStyle = "rgba(201, 224, 230, .13)";
    ctx.lineWidth = 1;
    for (let x = 0; x < width; x += 40) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, height);
      ctx.stroke();
    }
    for (let y = 0; y < height; y += 40) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
      ctx.stroke();
    }

    const cameraId = document.getElementById("zone-camera")?.value;
    const zoneType = document.getElementById("zone-type")?.value || "Exit";
    const points = cameraId && state.zones[cameraId] ? state.zones[cameraId].points : [];
    if (points.length) {
      ctx.beginPath();
      points.forEach((point, index) => {
        const x = point.x * width;
        const y = point.y * height;
        if (index === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      if (points.length >= 3) ctx.closePath();
      ctx.fillStyle = "rgba(71, 187, 171, .18)";
      if (points.length >= 3) ctx.fill();
      ctx.strokeStyle = zoneType === "Restricted" ? "#ffb454" : "#71cbbb";
      ctx.lineWidth = 2;
      ctx.stroke();
      points.forEach(point => {
        ctx.beginPath();
        ctx.arc(point.x * width, point.y * height, 4, 0, Math.PI * 2);
        ctx.fillStyle = "#fff";
        ctx.fill();
      });
    }
    count.textContent = points.length + " point" + (points.length === 1 ? "" : "s");
  }

  function renderTransfers() {
    const body = document.getElementById("transfer-rows");
    if (!body) return;
    const filter = document.getElementById("transfer-filter")?.value || "all";
    const transfers = [
      { id: "TR-104", path: "CAM-09 to CAM-12", area: "Berth to Concourse", time: "14:29:04", state: "Pending review" },
      { id: "TR-103", path: "CAM-04 to CAM-09", area: "Loading Bay to Berth", time: "14:22:18", state: "Pending review" },
      { id: "TR-102", path: "CAM-12 to CAM-04", area: "Concourse to Loading Bay", time: "14:12:33", state: "Pending review" }
    ];
    body.replaceChildren();
    transfers.filter(item => filter === "all" || (filter === "reviewed") === state.reviewedTransfers.includes(item.id))
      .forEach(item => {
        const row = document.createElement("tr");
        [item.id, item.path, item.area, item.time].forEach(value => row.appendChild(element("td", "", value)));
        const reviewed = state.reviewedTransfers.includes(item.id);
        const stateCell = element("td", "", reviewed ? "Reviewed locally" : item.state);
        const actionCell = document.createElement("td");
        const button = element("button", reviewed ? "secondary" : "", reviewed ? "Undo" : "Mark reviewed");
        button.type = "button";
        button.dataset.reviewTransfer = item.id;
        actionCell.appendChild(button);
        row.append(stateCell, actionCell);
        body.appendChild(row);
      });
  }

  function renderIncidents(query) {
    const list = document.getElementById("incident-list");
    if (!list) return;
    const search = (query || "").trim().toLowerCase();
    const entries = SAMPLE_INCIDENTS.concat(state.simulationEvents.map(event => ({
      id: event.id,
      type: event.type,
      camera: event.camera,
      time: event.time,
      level: event.level,
      detail: event.detail
    })));
    list.replaceChildren();
    entries.filter(item => [item.id, item.type, item.camera, item.detail].join(" ").toLowerCase().includes(search))
      .forEach(item => {
        const article = element("article", "panel");
        const heading = element("div", "spaced");
        heading.append(element("h2", "", item.type), element("span", "status " + (item.level === "HIGH" ? "warn" : ""), item.level));
        article.append(heading, element("p", "muted small", item.id + " - " + item.camera + " - " + item.time), element("p", "", item.detail));
        const button = element("button", "secondary", "Build response checklist");
        button.type = "button";
        button.dataset.playbook = item.type;
        article.appendChild(button);
        list.appendChild(article);
      });
    if (!list.children.length) list.appendChild(element("p", "muted", "No incidents match this search."));
  }

  function renderSimulationEvents() {
    const list = document.getElementById("simulation-events");
    if (!list) return;
    list.replaceChildren();
    state.simulationEvents.slice().reverse().forEach(event => {
      const item = element("li", "", event.time + " - " + event.type + " at " + event.camera + " (intensity " + event.intensity + "%)");
      list.appendChild(item);
    });
    if (!list.children.length) list.appendChild(element("li", "muted", "No simulated events in this workspace yet."));
    setText("simulation-count", String(state.simulationEvents.length));
  }

  function setupMonitoring() {
    renderMonitoring();
    document.getElementById("camera-grid")?.addEventListener("click", event => {
      const target = event.target;
      if (!(target instanceof HTMLElement)) return;
      const toggleId = target.dataset.monitorToggle;
      const privacyId = target.dataset.privacyToggle;
      const camera = cameraById(toggleId || privacyId || "");
      if (!camera) return;
      if (toggleId) camera.enabled = !camera.enabled;
      if (privacyId) camera.privacyBlur = !camera.privacyBlur;
      saveState();
      renderMonitoring();
    });
  }

  function setupConnections() {
    renderConnections();
    const form = document.getElementById("connection-form");
    const type = document.getElementById("connection-type");
    const uri = document.getElementById("connection-uri");
    const result = document.getElementById("connection-test-result");
    type?.addEventListener("change", () => {
      if (!uri) return;
      uri.placeholder = type.value === "Webcam" ? "0 or webcam://0" : type.value === "HLS" ? "https://host/path/stream.m3u8" : "rtsp://host:554/path";
    });
    document.getElementById("test-connection")?.addEventListener("click", () => {
      const valid = validSource(type.value, uri.value.trim());
      result.textContent = valid
        ? "URI format is valid. No camera or backend connection was attempted."
        : "URI format does not match the selected source type.";
      result.className = valid ? "status ok" : "status off";
    });
    form?.addEventListener("submit", event => {
      event.preventDefault();
      const name = document.getElementById("connection-name").value.trim();
      const sourceType = type.value;
      const sourceUri = uri.value.trim();
      if (!name || !validSource(sourceType, sourceUri)) {
        result.textContent = "Enter a name and a valid URI for the selected source type.";
        result.className = "status off";
        return;
      }
      state.cameras.push({
        id: "CAM-" + Date.now().toString(36).toUpperCase(),
        name,
        type: sourceType,
        uri: sourceUri,
        enabled: false,
        privacyBlur: true
      });
      saveState();
      renderConnections();
      form.reset();
      result.textContent = "Connection profile added to this workspace.";
      result.className = "status ok";
    });
    document.getElementById("connection-rows")?.addEventListener("click", event => {
      const target = event.target;
      if (!(target instanceof HTMLElement) || !target.dataset.removeCamera) return;
      state.cameras = state.cameras.filter(camera => camera.id !== target.dataset.removeCamera);
      saveState();
      renderConnections();
    });
  }

  function setupZones() {
    const cameraSelect = document.getElementById("zone-camera");
    fillCameraSelect(cameraSelect);
    renderZoneCanvas();
    cameraSelect?.addEventListener("change", renderZoneCanvas);
    document.getElementById("zone-type")?.addEventListener("change", renderZoneCanvas);
    document.getElementById("zone-canvas")?.addEventListener("pointerdown", event => {
      const canvas = event.currentTarget;
      const bounds = canvas.getBoundingClientRect();
      const id = cameraSelect.value;
      if (!id) return toast("Add a camera profile on the Camera Connections page first.");
      const current = state.zones[id] && state.zones[id].type === document.getElementById("zone-type").value
        ? state.zones[id].points
        : [];
      current.push({ x: (event.clientX - bounds.left) / bounds.width, y: (event.clientY - bounds.top) / bounds.height });
      state.zones[id] = { type: document.getElementById("zone-type").value, points: current };
      renderZoneCanvas();
    });
    document.getElementById("clear-zone")?.addEventListener("click", () => {
      const id = cameraSelect.value;
      if (id) delete state.zones[id];
      renderZoneCanvas();
      toast("Unsaved polygon cleared.");
    });
    document.getElementById("save-zone")?.addEventListener("click", () => {
      const id = cameraSelect.value;
      const zone = state.zones[id];
      if (!zone || zone.points.length < 3) return toast("Add at least three points before saving a zone.");
      saveState();
      toast(zone.type + " zone saved locally for " + (cameraById(id)?.name || id) + ".");
    });
    window.addEventListener("resize", renderZoneCanvas);
  }

  function setupMultiCamera() {
    renderTransfers();
    document.getElementById("transfer-filter")?.addEventListener("change", renderTransfers);
    document.getElementById("transfer-rows")?.addEventListener("click", event => {
      const target = event.target;
      if (!(target instanceof HTMLElement) || !target.dataset.reviewTransfer) return;
      const id = target.dataset.reviewTransfer;
      state.reviewedTransfers = state.reviewedTransfers.includes(id)
        ? state.reviewedTransfers.filter(item => item !== id)
        : state.reviewedTransfers.concat(id);
      saveState();
      renderTransfers();
    });
  }

  function setupIncidentCommander() {
    const search = document.getElementById("incident-search");
    renderIncidents("");
    search?.addEventListener("input", () => renderIncidents(search.value));
    document.getElementById("incident-list")?.addEventListener("click", event => {
      const target = event.target;
      if (!(target instanceof HTMLElement) || !target.dataset.playbook) return;
      const title = document.getElementById("playbook-title");
      const output = document.getElementById("playbook-output");
      title.textContent = target.dataset.playbook + " response checklist";
      output.replaceChildren();
      const steps = [
        "Confirm the alert visually and identify the affected camera and zone.",
        "Notify the on-site safety lead and follow the local response procedure.",
        "Keep exits clear and direct people away from the affected area.",
        "Record the verification result and reassess conditions before closing the incident."
      ];
      steps.forEach(step => output.appendChild(element("li", "", step)));
      document.getElementById("playbook-panel").hidden = false;
    });
  }

  function setupSimulator() {
    fillCameraSelect(document.getElementById("simulation-camera"));
    renderSimulationEvents();
    document.getElementById("simulation-form")?.addEventListener("submit", event => {
      event.preventDefault();
      const camera = document.getElementById("simulation-camera").value;
      if (!camera) return toast("Add a camera profile first.");
      const intensity = Number(document.getElementById("simulation-intensity").value);
      state.simulationEvents.push({
        id: "SIM-" + Date.now().toString(36).toUpperCase(),
        camera,
        type: document.getElementById("simulation-type").value,
        intensity,
        level: intensity >= 80 ? "HIGH" : intensity >= 45 ? "WARN" : "INFO",
        time: new Date().toLocaleTimeString(),
        detail: "Workspace simulation event. No backend event was sent."
      });
      saveState();
      renderSimulationEvents();
      toast("Demo event added locally. No backend event was sent.");
    });
    document.getElementById("simulation-reset")?.addEventListener("click", () => {
      state.simulationEvents = [];
      saveState();
      renderSimulationEvents();
      toast("Workspace simulation events cleared.");
    });
  }

  function setupHealth() {
    const status = document.getElementById("storage-status");
    document.getElementById("check-storage")?.addEventListener("click", () => {
      try {
        const key = STORAGE_KEY + "-probe";
        localStorage.setItem(key, "ok");
        localStorage.removeItem(key);
        status.textContent = "Available";
        status.className = "status ok";
      } catch (error) {
        console.error("Browser storage check failed.", error);
        status.textContent = "Unavailable";
        status.className = "status off";
      }
      setText("health-checked-at", new Date().toLocaleString());
    });
    document.getElementById("refresh-health")?.addEventListener("click", () => {
      setText("health-checked-at", new Date().toLocaleString());
      toast("Workspace-only checks refreshed. No network health check was performed.");
    });
    setText("health-checked-at", "Not checked in this session");
  }

  const page = document.body.dataset.page;
  if (page === "monitoring") setupMonitoring();
  if (page === "connections") setupConnections();
  if (page === "zones") setupZones();
  if (page === "multi-camera") setupMultiCamera();
  if (page === "incident-commander") setupIncidentCommander();
  if (page === "simulator") setupSimulator();
  if (page === "health") setupHealth();
})();
