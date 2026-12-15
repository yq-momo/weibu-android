window.weibuChatRespond = window.createWeibuChatTransport('/api/chat');
// Older Android System WebViews understand grid gap, but not flex gap.
function checkFlexSpacing() {
  const test = document.createElement('div');
  test.style.cssText = 'position:fixed;display:flex;flex-direction:column;row-gap:1px';
  test.append(document.createElement('i'), document.createElement('i'));
  document.body.append(test);
  document.body.classList.toggle('no-flex-gap', test.scrollHeight !== 1);
  test.remove();
}
checkFlexSpacing();
// WebView 83 leaves an orange rectangle on every tapped control. Keep a
// visible keyboard outline on those engines, just as :focus-visible does now.
if (!CSS.supports('selector(:focus-visible)')) {
  document.addEventListener('pointerdown', () => document.body.classList.add('touch-focus'), true);
  document.addEventListener('keydown', () => document.body.classList.remove('touch-focus'), true);
}
initTheme();
render();
refreshBusiness();
startUpdateChecks();

function syncFloatingLayout() {
  const n = document.getElementById('nav');
  if (n && n.offsetHeight)
    document.documentElement.style.setProperty(
      '--nav-height',
      n.getBoundingClientRect().height + 'px',
    );
}
syncFloatingLayout();
window.addEventListener('resize', syncFloatingLayout, { passive: true });
if (window.ResizeObserver)
  new ResizeObserver(syncFloatingLayout).observe(
    document.getElementById('nav'),
  );
