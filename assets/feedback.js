/* KATS + KAT ART — Beta popout */
(() => {
  'use strict';
  const isStudio = /\/kat-art\//.test(location.pathname);
  // Derive site root from this script's own URL (<root>/assets/feedback.js)
  const ROOT = document.currentScript
    ? new URL('../', document.currentScript.src).pathname
    : './';
  const KAT_ART_URL = ROOT + 'kat-art/home/';

  const STYLE = `
  .kat-modal{position:fixed;inset:0;z-index:300;display:none;align-items:center;justify-content:center;padding:16px;background:rgba(15,10,20,0.68);backdrop-filter:blur(4px)}
  .kat-modal.show{display:flex}
  .kat-modal-card{position:relative;width:min(460px,100%);background:var(--surface,#fdfdfe);color:var(--text-primary,#2b211c);border:2px solid var(--accent,#f67738);border-radius:20px;padding:24px;text-align:center;box-shadow:0 24px 70px rgba(0,0,0,0.45);font-family:'Nunito',system-ui,-apple-system,'Segoe UI',sans-serif}
  body[data-mode] .kat-modal-card{background:#231e29;color:#f5f3f7;border-color:#f67738}
  :root[data-theme="light"] body[data-mode] .kat-modal-card{background:#fdfdfe;color:#2b211c}
  .kat-beta-logo{width:66px;height:66px;border-radius:16px;object-fit:contain;background:var(--bg-main,#f67738);border:1px solid rgba(0,0,0,.08);margin-bottom:6px}
  .kat-beta-badge{display:inline-block;background:#f67738;color:#fff;font-size:.7rem;font-weight:900;letter-spacing:1px;padding:3px 10px;border-radius:999px}
  .kat-beta-head h2{margin:6px 0 8px;font-family:'Caveat','Segoe Script',cursive;font-size:2.4rem;line-height:1}
  .kat-beta-intro{font-size:.96rem;line-height:1.55;margin:0 0 20px;color:var(--text-secondary,#5c4b43)}
  body[data-mode] .kat-beta-intro{color:#c4bccd}
  :root[data-theme="light"] body[data-mode] .kat-beta-intro{color:#5c4b43}
  .kat-ok-btn{background:#f67738;color:#fff;border:none;border-radius:999px;padding:11px 42px;font:inherit;font-size:1rem;font-weight:900;cursor:pointer;min-height:44px;text-decoration:none;display:inline-block}
  .kat-ok-btn:hover{filter:brightness(1.08)}
  .kat-beta-fab{position:fixed;right:14px;bottom:14px;z-index:120;background:#f67738;color:#fff;border:2px solid rgba(255,255,255,.35);border-radius:999px;padding:9px 15px;font-family:'Caveat',cursive;font-size:1.15rem;font-weight:700;cursor:pointer;box-shadow:0 8px 22px rgba(0,0,0,.35);display:flex;align-items:center;gap:6px;min-height:42px}
  .kat-beta-fab span{font-family:system-ui,sans-serif;font-size:.6rem;font-weight:900;letter-spacing:1px;background:rgba(0,0,0,.25);padding:2px 6px;border-radius:999px}
  .kat-beta-fab:hover{filter:brightness(1.08)}
  `;

  function $(id) { return document.getElementById(id); }

  function ensureModal() {
    if ($('katArtBetaModal')) return;
    const st = document.createElement('style');
    st.id = 'katFeedbackStyles';
    st.textContent = STYLE;
    document.head.appendChild(st);

    const wrap = document.createElement('div');
    wrap.id = 'katArtBetaModal';
    wrap.className = 'kat-modal';
    wrap.setAttribute('aria-hidden', 'true');
    wrap.innerHTML = `
      <div class="kat-modal-card" role="dialog" aria-modal="true" aria-labelledby="katBetaTitle">
        <img class="kat-beta-logo" src="${ROOT}assets/banner.webp" alt="KATS cat logo">
        <div class="kat-beta-head">
          <span class="kat-beta-badge">BETA</span>
          <h2 id="katBetaTitle">KAT ART</h2>
        </div>
        <p class="kat-beta-intro">KAT ART is in <strong>Beta</strong> — tickets are in the server so we can read your feedback.</p>
        <a class="kat-ok-btn" id="katBetaOk" href="${KAT_ART_URL}">OK</a>
      </div>`;
    document.body.appendChild(wrap);
    wrap.addEventListener('click', (e) => { if (e.target === wrap) closeBeta(); });

    if (isStudio && !$('katBetaFab')) {
      const fab = document.createElement('button');
      fab.id = 'katBetaFab';
      fab.className = 'kat-beta-fab';
      fab.innerHTML = 'KAT ART <span>BETA</span>';
      fab.title = 'KAT ART Beta';
      fab.addEventListener('click', openBeta);
      document.body.appendChild(fab);
    }
  }

  function openBeta() {
    ensureModal();
    const m = $('katArtBetaModal');
    m.classList.add('show');
    m.setAttribute('aria-hidden', 'false');
  }
  function closeBeta() {
    const m = $('katArtBetaModal');
    if (m) { m.classList.remove('show'); m.setAttribute('aria-hidden', 'true'); }
  }

  document.addEventListener('click', (e) => {
    const trigger = e.target.closest('[data-kat-beta]');
    if (trigger) { e.preventDefault(); openBeta(); }
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeBeta(); });
  ensureModal();
  window.KATFeedback = { openBeta, closeBeta };
})();
