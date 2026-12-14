

// One entry per letter used in the map
const STATES = {
  ".": { label: "Up", color: "#22c55e" },
  "D": { label: "Down", color: "#ef4444" },
  "M": { label: "Missing row", color: "#64748b" },
  "X": { label: "Decommissioned", color: "#334155" },
  "S": { label: "Sleeping", color: "#f59e0b" }
};
const SLOTS = 576;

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

  document.querySelectorAll("button").forEach((button) => {
    button.classList.toggle("active", button.dataset.filter === filter);
  });
}

function slotTime(slot) {
  const time = new Date(Date.UTC(2026, 11, 7) + slot * 5 * 60 * 1000);
  return time.toISOString().slice(0, 16).replace("T", " ") + " UTC";
}

function drawMap(grid) {
  const canvas = get("map");
  const pen = canvas.getContext("2d");
  const names = Object.keys(grid);
  const width = canvas.width / SLOTS;

  // one small rectangle for every cell and every 5 minutes
  names.forEach((name, row) => {
    for (let slot = 0; slot < SLOTS; slot++) {
      pen.fillStyle = STATES[grid[name][slot]].color;
      pen.fillRect(slot * width, row, width, 1);
    }
  });

  // line where day 2 starts
  pen.fillStyle = "#ffffff";
  pen.fillRect(canvas.width / 2 - 1, 0, 2, canvas.height);

  get("legend").innerHTML = Object.values(STATES)
    .map((s) => `<span><i style="background:${s.color}"></i>${s.label}</span>`)
    .join("");

  const tooltip = get("tooltip");
  canvas.addEventListener("mousemove", (event) => {
    const slot = Math.min(SLOTS - 1, Math.floor(event.offsetX / canvas.clientWidth * SLOTS));
    const row = Math.min(names.length - 1, Math.floor(event.offsetY / canvas.clientHeight * canvas.height));
    const name = names[row];
    tooltip.textContent = `${name} · ${STATES[grid[name][slot]].label} · ${slotTime(slot)}`;
    tooltip.hidden = false;
    // keep the tooltip inside the box near the right edge
    const x = canvas.offsetLeft + event.offsetX;
    const nearRight = x > canvas.clientWidth - 320;
    tooltip.style.left = (nearRight ? x - tooltip.offsetWidth - 12 : x + 12) + "px";
    tooltip.style.top = (canvas.offsetTop + event.offsetY + 12) + "px";
  });
  canvas.addEventListener("mouseleave", () => { tooltip.hidden = true; });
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
    document.querySelectorAll("button").forEach((button) => {
      button.addEventListener("click", () => showIncidents(data.incidents, button.dataset.filter));
    });
    drawMap(data.grid);
    showSuspects(data.suspects);
  })
  .catch((error) => {
    console.error(error);
    get("error").hidden = false;
  });