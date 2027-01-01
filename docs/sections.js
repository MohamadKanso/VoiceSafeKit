// Preserve links to individual sections when a chapter starts closed.
function revealSection() {
  const target = document.getElementById(location.hash.slice(1));
  const chapter = target?.closest("details");
  if (!chapter) return;
  chapter.open = true;
  target.scrollIntoView();
}

window.addEventListener("hashchange", revealSection);
revealSection();

// Keep all chapters available when printing the paper.
let closed = [];
window.addEventListener("beforeprint", () => {
  closed = [...document.querySelectorAll("details:not([open])")];
  closed.forEach(section => { section.open = true; });
});
window.addEventListener("afterprint", () => {
  closed.forEach(section => { section.open = false; });
});
