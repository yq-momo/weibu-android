const icons = {
  writeLetter: '<path d="M13 4H6a2 2 0 0 0-2 2v11a3 3 0 0 0 3 3h11a2 2 0 0 0 2-2v-7M8 16l1.1-4.4L18 2.7a1.1 1.1 0 0 1 1.6 0l1.7 1.7a1.1 1.1 0 0 1 0 1.6L12.4 15 8 16Zm8-11l3 3"/>',
  clip: '<path d="m19 10-8.4 8.4a5 5 0 0 1-7-7l8.2-8.2a3.55 3.55 0 1 1 5 5l-8 8a2 2 0 0 1-2.8-2.8l7-7" transform="translate(1 1)"/>',
  folio: '<path d="M6 2.5h8L19 8v11.4c0 1-.8 1.6-1.8 1.6H6.8C5.8 21 5 20.3 5 19V4.3q0-1.8 1-1.8ZM14 2.5V8h5M9 12h6m-6 4h4"/>',
  photo: '<rect x="2.8" y="3.7" width="18.4" height="16.6" rx="3"/><circle cx="9" cy="9" r="1.7"/><path d="m3 18 4-4 3 3 5.7-6 5.4 6"/>',
  add: '<path d="M12 5v14M5 12h14"/>',
  crossing: '<g transform="translate(-6 -6) scale(.333333)" stroke="none"><path fill="var(--ink)" d="M28,56Q65,58 80,35Q81,64 63,70Q50.24,72.9 40.5,67.73Q60,64 74,48Q56,63 35.06,64Q31.25,60.75 28,56Z"/><circle cx="41" cy="40" r="10" fill="var(--sun)"/></g>',
  trail: '<path d="M7 18h9a4 4 0 1 0 0-8H9a3 3 0 0 1 0-6h6"/><circle cx="4.5" cy="18" r="2.5"/><path d="m14 1 3 3-3 3"/>',
  move: '<path d="M5 9h14M5 15h14"/>',
  archive: '<path d="M3 11l3-6h12l3 6v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM3 11h5l1.5 3h5l1.5-3h5"/>',
  up: '<path d="m6 15 6-6 6 6"/>',
  link: '<path d="m10 13 4-4m-7 2-2 2a4.25 4.25 0 0 0 6 6l3-3m-4-8 3-3a4.25 4.25 0 0 1 6 6l-2 2"/>',
  down: '<path d="m5.5 9 6.5 6.5L18.5 9"/>',
  left: '<path d="M15 5l-7 7 7 7"/>',
  right: '<path d="M9 5l7 7-7 7"/>',
  edit: '<path d="M5 15 16.5 3.5a2.8 2.8 0 0 1 4 4L9 19l-5 1zM14 6l4 4M12 20h9"/>',
  duration: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  arrow: '<path d="M6 18 18 6M6 6h12v12"/>',
  book: '<path d="M12 6Q7 3 3 5v14q4-2 9 1 5-3 9-1V5q-4-2-9 1v14M6 9l3 1m6 0 3-1"/>',
  today: '<path class="nav-sun" d="M5 13a7 7 0 0 1 14 0Z"/><path d="M2 13h20M5 17h14m-10 4h6"/>',
  plan: '<rect x="3.3" y="5.3" width="17.4" height="16" rx="3" class="nav-ink"/><path d="M8 3v5M16 3v5M3.3 10.7h17.4"/><g fill="currentColor" stroke="none"><circle cx="7.8" cy="15.5" r=".9"/><circle cx="12" cy="15.5" r=".9"/><circle cx="16.2" cy="15.5" r=".9"/></g>',
  growth:
    '<path class="nav-ink" d="M12 22c-.8-5.7.8-9.2 2.1-11.1M12.1 16C5.4 16 2.6 11.7 2.1 7.2c6.5-.1 10.1 3.4 10 8.8ZM13.4 12.1C13.8 5.4 17.7 2.4 23 2c.2 6.2-3.9 10.2-9.6 10.1Z"/>',
  ai: '<path d="M3 11c0-4.6 4-7.7 9-7.7s9 3.1 9 7.7-4 7.5-9 7.5c-1.5 0-3-.3-4.2-.8L4 20l1.2-4.2A6.8 6.8 0 0 1 3 11Z"/><g fill="currentColor" stroke="none"><circle cx="8" cy="11" r="1"/><circle cx="12" cy="11" r="1"/><circle cx="16" cy="11" r="1"/></g>',
  intensity: '<path d="M5 19v-4M12 19V9m7 10V4" stroke-width="2.5"/>',
  shield: '<path d="M12 2.8q4 2.5 8 2.8v5.2c0 5-3.8 8.6-8 10.7-4.2-2.1-8-5.7-8-10.7V5.6q4-.3 8-2.8Z"/><path d="m9 12 2 2 4-5"/>',
  update: '<path d="M3.5 11a8.2 8.2 0 1 1 2.3 7m-2.3-12v5h5M12 8v4l3 2"/>',
  database: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0"/>',
  feedback: '<path d="M14 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-9"/><path d="m8 16 1-4 9-9q3-2 3 2l-9 10z"/>',
  settings:
    '<circle cx="12" cy="12" r="3"/><path d="m10 2-.7 3-2 .9-2.7-1.3-2 3.4 2 2.2v2.6l-2 2.2 2 3.4 2.7-1.3 2 .9.7 3h4l.7-3 2-.9 2.7 1.3 2-3.4-2-2.2v-2.6l2-2.2-2-3.4-2.7 1.3-2-.9L14 2z"/>',
  send: '<path d="M12 20V5M5 12l7-7 7 7"/>',
  check: '<path d="m5 12 4 4 10-10"/>',
  medal:
    '<circle cx="12" cy="10" r="7"/><path d="m8 16-2 6 6-3 6 3-2-6M12 5v10M12 11c-4 0-5-3-5-4 3 0 5 1 5 4Zm0 0c3-3 5-3 5-4-3 0-5 1-5 4Z"/>',
};
const icon = (name, size = 24) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name]}</svg>`;
const chatGlyph = (name) =>
  `<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${name === 'help' ? '<circle cx="12" cy="12" r="9"/><path d="M9.3 9a2.7 2.7 0 0 1 5.4.2c0 2-2.7 2.2-2.7 4.2"/><circle cx="12" cy="16.8" r=".65" fill="currentColor" stroke="none"/>' : '<path d="m6.5 6.5 11 11m0-11-11 11"/>'}</svg>`;
const sendGlyph = (stop = false) =>
  `<svg viewBox="0 0 24 24" fill="none" aria-hidden="true">${stop ? '<rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"/>' : '<path d="M12 19V5m-6 6 6-6 6 6" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>'}</svg>`;
const quickGlyph = (i) =>
  `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${['<rect x="4" y="3" width="12" height="14" rx="2"/><path d="M7 7h6M7 11h6"/>', '<rect x="3" y="5" width="14" height="12" rx="2"/><path d="M6 3v4m8-4v4M3 9h14M7 12h2m2 0h2"/>', '<path d="M10 4c-4 0-7 2.5-7 6s3 6 7 6c1 0 2-.2 3-.6l3 1 .2-3C17.4 12.6 18 11.4 18 10c0-3.5-4-6-8-6Z"/><path d="M7 10h.01M10 10h.01M13 10h.01" stroke-width="2"/>', '<path d="M4 5h12v9H9l-4 3v-3H4z"/><path d="M7 8h6m-6 3h4"/>'][i]}</svg>`;
