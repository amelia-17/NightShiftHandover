// Draws the console from results.json, which pipeline.py writes.

// One entry per letter used in the map
const STATES = {
  ".": { label: "Up", color: "#1e2b33" },
  "D": { label: "Down", color: "#ef4444" },
  "M": { label: "Missing row", color: "#64748b" },
  "X": { label: "Decommissioned", color: "#7c6a9c" },
  "S": { label: "Sleeping", color: "#f59e0b" }
};
const SLOTS = 576;
const TOP = 20;          // room for the time labels above the map

const get = (id) => document.getElementById(id);

function showSummary(data) {
  const s = data.summary;
  get("clean").textContent = s.clean_readings.toLocaleString("en-US");
  get("traffic").textContent = s.total_gb.toLocaleString("en-US");
  get("unplanned").textContent = s.unplanned;
  get("prb").textContent = s.mean_prb;
  get("sleeping").textContent = data.suspects.length;
}

function showIncidents(incidents, filter) {
  const list = incidents.filter((x) => filter === "all" || x.type === filter);
  get("count").textContent = list.length + " shown";
  get("rows").innerHTML = list.map((x) => `
    <tr>
      <td>${x.site_id}</td>
      <td>${x.cells.join(", ")}</td>
      <td>${x.start}</td>
      <td>${x.end}</td>
      <td>${x.duration_min}</td>
      <td><span class="badge ${x.type}">${x.type}</span></td>
    </tr>`).join("");

  document.querySelectorAll("[data-filter]").forEach((button) => {
    button.classList.toggle("active", button.dataset.filter === filter);
  });
}

function slotTime(slot) {
  const time = new Date(Date.UTC(2026, 11, 7) + slot * 5 * 60 * 1000);
  return time.toISOString().slice(0, 16).replace("T", " ") + " UTC";
}

// Draw one row per name. Problem view has tall rows with names; full view has 2 px rows.
function paintMap(grid, names, showNames) {
  const canvas = get("map");
  const left = showNames ? 90 : 0;                    // room for cell names
  const rowHeight = showNames ? 16 : 2;
  canvas.width = canvas.parentElement.clientWidth - 24;
  canvas.height = TOP + names.length * rowHeight;
  const pen = canvas.getContext("2d");
  const slotWidth = (canvas.width - left) / SLOTS;
  pen.font = "11px system-ui";

  names.forEach((name, row) => {
    const y = TOP + row * rowHeight;
    const height = showNames ? rowHeight - 3 : rowHeight;   // gap between tall rows
    for (let slot = 0; slot < SLOTS; slot++) {
      pen.fillStyle = STATES[grid[name][slot]].color;
      pen.fillRect(left + slot * slotWidth, y, slotWidth + 0.5, height);
    }
    if (showNames) {
      pen.fillStyle = "#dee3e8";
      pen.fillText(name, 0, y + 11);
    }
  });

  // a label every 6 hours, and a line where day 2 starts
  pen.fillStyle = "#98a3ab";
  for (let slot = 0; slot < SLOTS; slot += 72) {
    const label = slot % 288 === 0 ? (slot === 0 ? "7 Dec" : "8 Dec") : ((slot / 12) % 24) + ":00";
    pen.fillText(label, left + slot * slotWidth, 12);
  }
  pen.fillStyle = "#ffffff";
  pen.fillRect(left + 288 * slotWidth, TOP, 1, canvas.height);

  canvas.onmousemove = (event) => {
    const slot = Math.floor((event.offsetX - left) / slotWidth);
    const row = Math.floor((event.offsetY - TOP) / rowHeight);
    const tooltip = get("tooltip");
    const name = names[row];
    if (slot < 0 || slot >= SLOTS || !name) { tooltip.hidden = true; return; }
    tooltip.textContent = `${name} · ${STATES[grid[name][slot]].label} · ${slotTime(slot)}`;
    tooltip.hidden = false;
    // keep the tooltip inside the box near the right edge
    const x = canvas.offsetLeft + event.offsetX;
    const nearRight = x > canvas.width - 320;
    tooltip.style.left = (nearRight ? x - tooltip.offsetWidth - 12 : x + 12) + "px";
    tooltip.style.top = (canvas.offsetTop + event.offsetY + 12) + "px";
  };
  canvas.onmouseleave = () => { get("tooltip").hidden = true; };
}

function showMap(data, view) {
  // problem cells = cells in an incident, plus the sleeping suspects
  const problems = new Set(data.incidents.flatMap((x) => x.cells));
  data.suspects.forEach((s) => problems.add(s.cell_id));
  const names = view === "all" ? Object.keys(data.grid) : [...problems].sort();
  paintMap(data.grid, names, view !== "all");
  document.querySelectorAll("[data-view]").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
  });
}

function showLegend() {
  get("legend").innerHTML = Object.values(STATES)
    .map((s) => `<span><i style="background:${s.color}"></i>${s.label}</span>`)
    .join("");
}

// Turn a day of values into the points of an SVG line; missing rows are skipped
function linePoints(values, highest) {
  return values
    .map((v, i) => v === null ? "" : `${i / (values.length - 1) * 600},${140 - v / highest * 130}`)
    .join(" ");
}

function showSuspects(suspects) {
  get("suspects").innerHTML = suspects.map((s) => {
    const highest = Math.max(...s.day1, ...s.day2);
    return `
      <div class="suspect">
        <b>${s.cell_id}</b> <span class="amber note">${s.start} to ${s.end}</span>
        <p>${s.reason}</p>
        <svg viewBox="0 0 600 160">
          <polyline fill="none" stroke="#38bdf8" points="${linePoints(s.day1, highest)}" />
          <polyline fill="none" stroke="#f59e0b" stroke-width="2" points="${linePoints(s.day2, highest)}" />
          <text x="0" y="10" fill="#98a3ab" font-size="11">${Math.round(highest)} MB</text>
          <text x="0" y="156" fill="#98a3ab" font-size="11">00:00</text>
          <text x="284" y="156" fill="#98a3ab" font-size="11">12:00</text>
          <text x="566" y="156" fill="#98a3ab" font-size="11">24:00</text>
        </svg>
      </div>`;
  }).join("");
}

fetch("results.json", { cache: "no-store" })
  .then((response) => response.json())
  .then((data) => {
    showSummary(data);
    showIncidents(data.incidents, "unplanned");   // open on what needs action
    document.querySelectorAll("[data-filter]").forEach((button) => {
      button.addEventListener("click", () => showIncidents(data.incidents, button.dataset.filter));
    });
    showLegend();
    showMap(data, "problems");
    document.querySelectorAll("[data-view]").forEach((button) => {
      button.addEventListener("click", () => showMap(data, button.dataset.view));
    });
    showSuspects(data.suspects);
  })
  .catch((error) => {
    console.error(error);
    get("error").hidden = false;
  });
