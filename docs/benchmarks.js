// Enhance the table in place. Positions use the exact counts, never rounded percentages.
const plot = document.querySelector("#plot");
const table = document.querySelector("#results");
const category = document.querySelector("#category");
const readout = document.querySelector("#readout");
const axes = document.querySelector(".axes");
const formatCount = n => n.toLocaleString("en-US");
const xPosition = percent => 100 * Math.log10(percent / 0.01) / Math.log10(30 / 0.01);

function tick(axis, value, position, origin) {
  const line = document.createElement("div");
  line.className = `tick ${axis}${origin ? " origin" : ""}`;
  line.style[axis === "x" ? "left" : "bottom"] = position + "%";
  line.setAttribute("aria-hidden", "true");
  const label = document.createElement("span");
  label.textContent = value + "%";
  line.append(label);
  plot.append(line);
}
for (const y of [0, 25, 50, 75, 100]) tick("y", y, y, y === 0);
for (const x of [0.01, 0.1, 1, 10]) tick("x", x, xPosition(x), x === 0.01);

const guide = document.createElement("div");
guide.id = "guide";
guide.hidden = true;
plot.append(guide);
let selected = null;
const points = Array.from(table.querySelectorAll("tr[data-label]"), row => {
  const point = document.createElement("div");
  point.className = "point " + row.className;
  const button = document.createElement("button");
  button.type = "button";
  const name = document.createElement("span");
  name.textContent = row.dataset.label;
  button.append(name);
  point.append(button);
  plot.append(point);

  const alarms = 100 * row.dataset.alarms / table.dataset.ordinary;
  point.style.setProperty("--x", xPosition(alarms) + "%");
  for (const node of [button, row]) {
    node.addEventListener("pointerenter", () => highlight(row));
    node.addEventListener("pointerleave", () => highlight(selected));
  }
  button.addEventListener("focus", () => highlight(row));
  button.addEventListener("blur", () => highlight(selected));
  button.addEventListener("click", () => {
    selected = selected === row ? null : row;
    highlight(selected);
  });
  return { row, point, button };
});

function highlight(active) {
  guide.hidden = readout.hidden = !active;
  axes.hidden = Boolean(active);
  if (active) {
    const hidden = active.cells[1].firstChild.textContent;
    const alarms = active.cells[2].firstChild.textContent;
    readout.textContent = hidden + " hidden · " + alarms + " false alarms";
  }
  for (const { row, point, button } of points) {
    row.classList.toggle("active", row === active);
    point.classList.toggle("active", row === active);
    button.setAttribute("aria-pressed", row === selected);
    if (row === active) {
      guide.style.width = point.style.getPropertyValue("--x");
      guide.style.height = point.style.getPropertyValue("--y");
      guide.style.color = getComputedStyle(point).color;
    }
  }
}

// Filters can bring the dots close together. Leave their positions exact
// and choose the nearest clear space for each label, longest names first.
function positionLabels() {
  const frame = plot.getBoundingClientRect();
  const labels = points.map(({ point, button }) => {
    const dot = point.getBoundingClientRect();
    const label = button.querySelector("span");
    const { width, height } = label.getBoundingClientRect();
    return { point, label, width, height, x: dot.left - frame.left, y: dot.top - frame.top };
  });
  // Keep neighbouring dots independently clickable, including at narrow widths.
  for (const item of labels) {
    const gap = Math.min(...labels.filter(other => other !== item)
      .map(other => Math.hypot(item.x - other.x, item.y - other.y)));
    item.point.classList.toggle("close", gap < 22);
    item.point.style.setProperty("--size", Math.max(4, Math.min(11, gap - 1)) + "px");
  }
  const occupied = labels.map(({ x, y }) => ({
    left: x - 12, right: x + 12, top: y - 12, bottom: y + 12
  }));
  for (const { point, label, x, y, width, height } of labels.sort((a, b) => b.width - a.width)) {
    const limit = frame.width - width;
    const centered = Math.max(0, Math.min(limit, x - width / 2));
    const sides = [x + 16, x - width - 16];
    if (point.classList.contains("piiranha")) sides.reverse();
    const offsets = [...sides, centered].filter(left => left >= 0 && left <= limit);
    findSpace:
    for (let rise = 0; rise < frame.height; rise += height + 6) {
      for (const dy of rise ? [-rise, rise] : [0]) {
        const top = y + dy - height / 2;
        const bottom = top + height;
        if (top < -10 || bottom > frame.height + 4) continue;
        for (const left of offsets) {
          const right = left + width;
          if (occupied.some(b => right > b.left && left < b.right &&
              bottom > b.top && top < b.bottom)) continue;
          occupied.push({ left: left - 6, right: right + 6, top: top - 4, bottom: bottom + 4 });
          label.style.setProperty("--label-x", (left - x) + "px");
          label.style.setProperty("--label-y", (top - y) + "px");
          const dx = Math.max(left, Math.min(right, x)) - x;
          const line = Math.hypot(dx, dy);
          point.style.setProperty("--length", Math.max(0, line - 18) + "px");
          point.style.setProperty("--angle", Math.atan2(dy, dx) + "rad");
          break findSpace;
        }
      }
    }
  }
}

function update() {
  const option = category.selectedOptions[0];
  plot.dataset.category = option.value;
  const total = Number(option.dataset.total);
  for (const { row, point, button } of points) {
    const count = Number(row.dataset[option.value]);
    const percent = 100 * count / total;
    const hidden = percent.toFixed(1) + "%";
    const alarms = row.cells[2].firstChild.textContent;
    const cell = row.cells[1];
    cell.firstChild.textContent = hidden;
    cell.querySelector("small").textContent = formatCount(count) + " / " + formatCount(total);
    point.style.setProperty("--y", percent + "%");
    const label = `${row.dataset.label}, ${hidden} hidden, ${alarms} false alarms`;
    button.setAttribute("aria-label", label);
    button.title = label;
  }
  positionLabels();
  highlight(selected);
}

category.addEventListener("change", update);
category.hidden = false;
plot.closest("figure").hidden = false;
update();
new ResizeObserver(positionLabels).observe(plot);
document.fonts.ready.then(positionLabels);
