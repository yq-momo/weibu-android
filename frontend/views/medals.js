// Each slot in the artwork refers to a particular existing achievement level.
// Slot zero is the neutral sprout before the first award, never an extra award.
const medalSlots = {
  bloom: [1, 2, 3, 4, 5],
  action: [6, 7, 8, 9, 10],
  baseline: [12, 13, 14, 15],
  restart: [11, 16, 17],
};

function growthMedal(kind, level = 1) {
  const slot = medalSlots[kind]?.[level - 1] ?? 0;
  // Background positions center the printed discs in the 6 × 3 sprite.
  const x = [0.6, 20.3, 40.1, 59.9, 79.7, 99.35][slot % 6];
  const y = [2.45, 50.55, 98.85][Math.floor(slot / 6)];
  return `<span class="growth-medal-art" aria-hidden="true" style="background-position:${x}% ${y}%"></span>`;
}
