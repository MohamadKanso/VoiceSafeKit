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
  highlight(selected);
}

category.addEventListener("change", update);
update();
category.hidden = false;
plot.closest("figure").hidden = false;
