/* SubX factory-signin.js (subx-factory master). DO NOT EDIT IN A ROOM REPO.
 * Source: github.com/jebbdykstra99/subx-factory  (version + sha256 in the room's FACTORY.lock)
 * Room differences belong in site.json (features, skin, rail, nests, minAge) or in EXCEPTIONS.md. */
(function () {
  'use strict';
  var host = window.__subxSigninHost;
  if (!host || typeof host.install !== 'function') {
    console.warn('factory-signin: host not ready');
    return;
  }
  if (host._installed) return;

  var GOOGLE_REDIRECT_KEY = 'subx.googleRedirect';
  function storageGet(store, key) {
    try { return store.getItem(key); } catch (e) { return null; }
  }
  function storageDel(store, key) {
    try { store.removeItem(key); } catch (e) {}
  }
  function setAuthPendingAttr(on) {
    try {
      var root = typeof document !== 'undefined' && document && document.documentElement;
      if (!root || typeof root.setAttribute !== 'function') return;
      if (on) root.setAttribute('data-auth-pending', '1');
      else root.removeAttribute('data-auth-pending');
    } catch (e) {}
  }
  function rememberGoogleRedirect() {
    try {
      sessionStorage.setItem(GOOGLE_REDIRECT_KEY, '1');
      var ok = sessionStorage.getItem(GOOGLE_REDIRECT_KEY) === '1';
      if (ok) setAuthPendingAttr(true);
      return ok;
    } catch (e) {
      return false;
    }
  }
  function peekGoogleRedirect() {
    return storageGet(sessionStorage, GOOGLE_REDIRECT_KEY) === '1' || storageGet(localStorage, GOOGLE_REDIRECT_KEY) === '1';
  }
  function clearGoogleRedirect() {
    storageDel(sessionStorage, GOOGLE_REDIRECT_KEY);
    storageDel(localStorage, GOOGLE_REDIRECT_KEY);
    setAuthPendingAttr(false);
  }
  if (peekGoogleRedirect()) setAuthPendingAttr(true);
  function currentAuthDomain() {
    var fbAuth = host.fbAuth;
    if (fbAuth && fbAuth.app && fbAuth.app.options && typeof fbAuth.app.options.authDomain === 'string') {
      return fbAuth.app.options.authDomain;
    }
    if (typeof host.authDomain === 'string') return host.authDomain;
    return '';
  }
  function canUseSameOriginRedirect() {
    var domain = currentAuthDomain();
    var hostName = (typeof location !== 'undefined' && location && typeof location.hostname === 'string') ? location.hostname : '';
    return !!(domain && hostName && domain === hostName);
  }
  // Mobile browsers (iPhone/iPad/iPod, iPadOS desktop-mode Safari, iOS Chrome
  // CriOS, iOS Firefox FxiOS, Android, any UA with Mobile) use same-tab
  // signInWithRedirect when auth is same-origin, instead of a popup.
  function isMobileSignInBrowser() {
    var nav = (typeof navigator !== 'undefined' && navigator) ? navigator : null;
    if (!nav) return false;
    var ua = typeof nav.userAgent === 'string' ? nav.userAgent : '';
    if (/iPhone|iPad|iPod|CriOS|FxiOS|Android|Mobile/i.test(ua)) return true;
    if (/Macintosh/i.test(ua) && typeof nav.maxTouchPoints === 'number' && nav.maxTouchPoints > 1) return true;
    return false;
  }
  var GOOGLE_BLOCKED_MSG = 'Allow pop-ups for this site in Safari and tap Try Google again, or sign in with email below.';
  var GOOGLE_REDIRECT_RECOVERY_MSG = 'Google sign-in did not finish. Tap Try Google again, or sign in with email below.';

  function isPopupBlockedCode(code) {
    return code === 'auth/popup-blocked'
      || code === 'auth/cancelled-popup-request'
      || code === 'auth/operation-not-supported-in-this-environment'
      || code === 'auth/operation-not-supported';
  }
  // Hide the normal join actions (Google, email, guest) so a blocked
  // notice replaces that block instead of sitting next to it. The 18+
  // checkbox and the error line stay visible.
  function setJoinActionsHidden(hide) {
    var panel = document.getElementById('cv-panel-login');
    if (panel && panel.classList) {
      if (hide) panel.classList.add('is-google-blocked');
      else panel.classList.remove('is-google-blocked');
    }
    var ids = ['cv-google-login', 'cv-use-email-btn', 'cv-guest-login'];
    var i;
    for (i = 0; i < ids.length; i++) {
      var el = document.getElementById(ids[i]);
      if (el) el.hidden = !!hide;
    }
    if (panel && typeof panel.querySelector === 'function') {
      var divider = panel.querySelector('.conv-modal-divider');
      if (divider) divider.hidden = !!hide;
    }
    var emailBox = document.getElementById('cv-email-signin');
    if (emailBox) {
      if (hide) {
        emailBox.setAttribute('data-blocked-prev-hidden', emailBox.hidden ? '1' : '0');
        emailBox.hidden = true;
      } else {
        var prev = emailBox.getAttribute('data-blocked-prev-hidden');
        if (prev === '0' || prev === '1') {
          emailBox.setAttribute('data-blocked-prev-hidden', '');
          emailBox.hidden = prev !== '0';
        }
      }
    }
  }
  function hideGoogleBlockedSheet() {
    var box = document.getElementById('cv-google-blocked');
    if (box) box.hidden = true;
    setJoinActionsHidden(false);
  }
  function showGoogleBlockedSheet(msg) {
    var err = document.getElementById('cv-login-err');
    if (err) {
      err.textContent = msg || GOOGLE_BLOCKED_MSG;
      err.classList.add('show');
    }
    setJoinActionsHidden(true);
    var box = document.getElementById('cv-google-blocked');
    if (!box) {
      box = document.createElement('div');
      box.id = 'cv-google-blocked';
      var retry = document.createElement('button');
      retry.id = 'cv-google-retry';
      retry.type = 'button';
      retry.className = 'conv-google-btn';
      retry.textContent = 'Try Google again';
      retry.addEventListener('click', function () {
        onGoogleClick();
      });
      var useEmail = document.createElement('button');
      useEmail.id = 'cv-google-use-email';
      useEmail.type = 'button';
      useEmail.className = 'conv-email-toggle';
      useEmail.textContent = 'Use email instead';
      useEmail.addEventListener('click', function () {
        hideGoogleBlockedSheet();
        if (err) { err.textContent = ''; err.classList.remove('show'); }
        toggleEmailAuth(true);
      });
      box.appendChild(retry);
      box.appendChild(useEmail);
      var hostEl = (err && err.parentNode) || document.getElementById('cv-panel-login');
      if (hostEl) {
        if (err && err.nextSibling) hostEl.insertBefore(box, err.nextSibling);
        else hostEl.appendChild(box);
      }
    }
    box.hidden = false;
  }

  function ensureJoinAuthCss() {
    if (document.getElementById('join-auth-css')) return;
    var st = document.createElement('style');
    st.id = 'join-auth-css';
    st.textContent =
      '.conv-modal-tabs.is-join-hidden{display:none;}#cv-panel-login.is-google-blocked #cv-google-login,#cv-panel-login.is-google-blocked .conv-modal-divider,#cv-panel-login.is-google-blocked #cv-use-email-btn,#cv-panel-login.is-google-blocked #cv-email-signin,#cv-panel-login.is-google-blocked #cv-guest-login{display:none;}.conv-email-toggle{width:100%;padding:0.55rem;margin:0.15rem 0 0.35rem;background:transparent;border:1px solid var(--border,rgba(0,0,0,0.14));border-radius:50px;cursor:pointer;font-size:0.82rem;font-weight:600;color:var(--text-muted,#666);}.conv-email-toggle:hover{color:var(--text,#111);}.cv-email-signin{margin-top:0.2rem;}.conv-google-btn{margin-bottom:0.2rem;}' +
      // Fallback for rooms that do not load the shared shell stylesheet.
      'html:not([data-subx-shell]) #cv-auth-overlay .conv-modal-check a,html:not([data-subx-shell]) #cv-auth-overlay .legal-consent a{color:var(--text,#0f1419);text-decoration:underline;}html:not([data-subx-shell]) #cv-auth-overlay .conv-modal-submit:disabled,html:not([data-subx-shell]) #cv-auth-overlay .conv-google-btn:disabled,html:not([data-subx-shell]) #cv-auth-overlay .conv-guest-btn:disabled{background:var(--bg,#fff);color:var(--text-muted,#536471);border:1px solid var(--text-muted,#536471);opacity:1;cursor:not-allowed;}';
    document.head.appendChild(st);
  }
  function ageCheckLabel() {
    var box = document.getElementById('cv-google-age');
    if (!box) return null;
    return box.closest('label') || box;
  }
  function fieldWrap(input) {
    if (!input) return null;
    return input.closest('.conv-modal-field') || input;
  }
  function toggleEmailAuth(forceOpen) {
    var box = document.getElementById('cv-email-signin');
    var btn = document.getElementById('cv-use-email-btn');
    if (!box) return;
    var open = forceOpen === true ? true : forceOpen === false ? false : box.hidden;
    box.hidden = !open;
    if (btn) btn.textContent = open ? 'Hide email' : 'Use email';
  }
  function ensureJoinAuthLayout() {
    var panel = document.getElementById('cv-panel-login');
    if (!panel) return;
    ensureJoinAuthCss();
    if (panel.getAttribute('data-join-layout') === '1') { ensureInAppNote(); return; }
    panel.setAttribute('data-join-layout', '1');

    var err = document.getElementById('cv-login-err');
    var ageLab = ageCheckLabel();
    var google = document.getElementById('cv-google-login');
    var divider = panel.querySelector('.conv-modal-divider');
    var guest = document.getElementById('cv-guest-login');
    var emailIn = document.getElementById('cv-login-email');
    var pwIn = document.getElementById('cv-login-pw');
    var loginBtn = document.getElementById('cv-login-btn');

    var emailBox = document.getElementById('cv-email-signin');
    if (!emailBox) {
      emailBox = document.createElement('div');
      emailBox.id = 'cv-email-signin';
      emailBox.className = 'cv-email-signin';
    }
    emailBox.hidden = true;

    var emailField = fieldWrap(emailIn);
    var pwField = fieldWrap(pwIn);
    if (emailField && emailField.parentNode !== emailBox) emailBox.appendChild(emailField);
    if (pwField && pwField.parentNode !== emailBox) emailBox.appendChild(pwField);
    if (loginBtn && loginBtn.parentNode !== emailBox) emailBox.appendChild(loginBtn);

    var gotoReg = document.getElementById('cv-goto-register');
    if (!gotoReg) {
      gotoReg = document.createElement('button');
      gotoReg.id = 'cv-goto-register';
      gotoReg.type = 'button';
      gotoReg.className = 'conv-guest-btn';
      gotoReg.textContent = 'Create an account';
    }
    if (gotoReg.parentNode !== emailBox) emailBox.appendChild(gotoReg);
    ensureForgotPasswordLink(emailBox);

    var useEmail = document.getElementById('cv-use-email-btn');
    if (!useEmail) {
      useEmail = document.createElement('button');
      useEmail.id = 'cv-use-email-btn';
      useEmail.type = 'button';
      useEmail.className = 'conv-email-toggle';
      useEmail.textContent = 'Use email';
    }

    if (divider) divider.textContent = 'or use email';

    [err, ageLab, google, divider, useEmail, emailBox, guest].forEach(function (n) {
      if (n) panel.appendChild(n);
    });
    ensureInAppNote();

    var reg = document.getElementById('cv-panel-register');
    if (reg && !document.getElementById('cv-goto-join')) {
      var back = document.createElement('button');
      back.id = 'cv-goto-join';
      back.type = 'button';
      back.className = 'conv-guest-btn';
      back.textContent = 'Continue with Google instead';
      var regErr = document.getElementById('cv-reg-err');
      if (regErr && regErr.nextSibling) reg.insertBefore(back, regErr.nextSibling);
      else if (reg.firstChild) reg.insertBefore(back, reg.firstChild);
      else reg.appendChild(back);
    }
  }

  // iPhone Safari (Block Pop-ups ON) only allows window.open() while the tap's
  // call stack is still running. Firebase compat 10.12.2 opens its Google popup
  // later: PopupOperation.execute() awaits resolver._initialize(), the resolver
  // awaits selectUnderlyingResolver(), and browser _openPopup() awaits
  // _getAppCheckToken() (App Check is active on subx.it) before window.open().
  // So open a blank popup NOW, inside the tap, and hand it to Firebase when the
  // SDK calls window.open() a few ticks later. If the blank popup itself is
  // blocked, change nothing and let Firebase report auth/popup-blocked.
  //
  // Hardening (Aegis K1 on PR #136):
  //  - one Google popup attempt at a time (googlePopupInFlight) and a unique
  //    window name per reservation, so a second tap can never reuse or blank a
  //    popup already handed to Firebase;
  //  - the shim only hands the reserved popup to an https://<authDomain>/__/auth/handler
  //    URL; every other window.open() call passes straight through;
  //  - a hard 5 s timeout restores window.open and closes an unused blank popup
  //    if Firebase never calls window.open and never settles.
  var googlePopupInFlight = false;
  var googlePopupSeq = 0;
  var googlePopupActive = null;
  var GOOGLE_POPUP_HARD_TIMEOUT_MS = 5000;
  var GOOGLE_POPUP_BUTTON_IDS = ['cv-google-login', 'cv-google-retry', 'cv-continue-google'];

  function setGooglePopupButtonsDisabled(disabled) {
    for (var i = 0; i < GOOGLE_POPUP_BUTTON_IDS.length; i++) {
      var b = document.getElementById(GOOGLE_POPUP_BUTTON_IDS[i]);
      if (!b) continue;
      try {
        b.disabled = !!disabled;
        if (disabled) b.setAttribute('aria-disabled', 'true');
        else b.removeAttribute('aria-disabled');
      } catch (e) {}
    }
  }

  function endGooglePopupAttempt(attempt) {
    if (attempt && googlePopupActive !== attempt) return;
    googlePopupActive = null;
    googlePopupInFlight = false;
    setGooglePopupButtonsDisabled(false);
  }

  function isFirebaseAuthHandlerUrl(url) {
    if (url === undefined || url === null) return false;
    var s = String(url);
    if (!s || typeof URL !== 'function') return false;
    var parsed;
    try { parsed = new URL(s); } catch (e) { return false; }
    if (parsed.protocol !== 'https:') return false;
    if (parsed.pathname !== '/__/auth/handler') return false;
    var domain = currentAuthDomain();
    if (!domain && typeof location !== 'undefined' && location && typeof location.hostname === 'string') {
      domain = location.hostname;
    }
    return !!domain && parsed.hostname === String(domain).toLowerCase();
  }

  function reserveGooglePopupForTap(attempt) {
    var w = (typeof window !== 'undefined') ? window : null;
    if (!w || typeof w.open !== 'function') return function () {};
    var reserved = null;
    var popupName = 'subx-google-signin-' + (++googlePopupSeq);
    try { reserved = w.open('', popupName); } catch (e) { reserved = null; }
    if (!reserved) return function () {};
    attempt.reserved = reserved;
    var origOpen = w.open;
    var handedOff = false;
    var released = false;
    var hardTimer = null;
    function clearHardTimer() {
      if (hardTimer !== null) {
        clearTimeout(hardTimer);
        hardTimer = null;
      }
    }
    function shim(url, name, features) {
      if (!handedOff && !released && reserved && !reserved.closed && isFirebaseAuthHandlerUrl(url)) {
        handedOff = true;
        clearHardTimer();
        if (w.open === shim) w.open = origOpen;
        try { reserved.location.href = url; } catch (e2) {}
        try { reserved.focus(); } catch (e3) {}
        return reserved;
      }
      // Not the Firebase auth handler (or already handed off): pass straight
      // through and leave the shim armed until the real handler call, settle, or timeout.
      return origOpen.apply(w, arguments);
    }
    w.open = shim;
    hardTimer = setTimeout(function () {
      hardTimer = null;
      if (handedOff || released) return;
      released = true;
      if (w.open === shim) w.open = origOpen;
      try { if (reserved && !reserved.closed) reserved.close(); } catch (e5) {}
      endGooglePopupAttempt(attempt);
    }, GOOGLE_POPUP_HARD_TIMEOUT_MS);
    return function releaseReservedPopup() {
      clearHardTimer();
      if (handedOff || released) return;
      released = true;
      if (w.open === shim) w.open = origOpen;
      try { if (reserved && !reserved.closed) reserved.close(); } catch (e4) {}
    };
  }

  function onGoogleClick() {
    var fbAuth = host.fbAuth;
    var err = document.getElementById('cv-login-err');
    if (!fbAuth) {
      err.textContent = 'Auth is not ready.';
      err.classList.add('show');
      return;
    }
    if (!host.accountsOpen() && !document.documentElement.classList.contains('acc-stew')) { err.textContent = host.ACC_CLOSED; err.classList.add('show'); return; }
    var age = document.getElementById('cv-google-age');
    if (!age || !age.checked) {
      err.textContent = host.ageGateMessage();
      err.classList.add('show');
      return;
    }
    // Re-entrancy guard (Aegis K1): while a Google popup attempt is in flight,
    // a second tap must not open or blank another reservation. Focus the
    // existing popup if it is still open and return.
    if (googlePopupInFlight) {
      var activePopup = googlePopupActive && googlePopupActive.reserved;
      if (activePopup && !activePopup.closed) {
        try { activePopup.focus(); } catch (eFocus) {}
      }
      return;
    }
    err.textContent = '';
    err.classList.remove('show');
    hideGoogleBlockedSheet();
    host.markAuthLand();
    clearGoogleRedirect();
    var provider = new firebase.auth.GoogleAuthProvider();
    function finishGoogle(cred) {
      hideGoogleBlockedSheet();
      clearGoogleRedirect();
      var u = cred && cred.user;
      if (u && !host.accountsOpen() && u.uid !== host.ADMIN_UID) return fbAuth.signOut().then(function () { throw new Error(host.ACC_CLOSED); });
      if (host.fbDb && u) {
        return host.ensurePublicProfile(u, '', {
          provider: 'google',
          createdAt: firebase.firestore.FieldValue.serverTimestamp()
        });
      }
    }
    function failGoogle(e) {
      var msg;
      if (e && e.code === 'auth/operation-not-allowed') {
        msg = 'Google sign-in is not available right now. Use email.';
      } else if (e && e.code === 'auth/popup-closed-by-user') {
        msg = 'Google sign-in cancelled.';
      } else {
        msg = authErrorMessage(e, 'Google sign-in failed.');
      }
      err.textContent = msg;
      err.classList.add('show');
    }
    function redirectGoogle() {
      var directMobile = !!(arguments.length && arguments[0]);
      var recoveryMsg = directMobile ? GOOGLE_REDIRECT_RECOVERY_MSG : GOOGLE_BLOCKED_MSG;
      // Never redirect cross-origin: iOS Safari ITP partitions third-party
      // firebaseapp.com storage and causes an infinite sign-in loop.
      if (!canUseSameOriginRedirect()) {
        clearGoogleRedirect();
        showGoogleBlockedSheet(recoveryMsg);
        return Promise.resolve();
      }
      // Fail-closed single-attempt sessionStorage guard: if storage is
      // unavailable or a redirect is already pending, show the blocked sheet.
      if (peekGoogleRedirect() || !rememberGoogleRedirect()) {
        clearGoogleRedirect();
        showGoogleBlockedSheet(recoveryMsg);
        return Promise.resolve();
      }
      var box = document.getElementById('cv-google-blocked');
      if (box) box.hidden = true;
      setJoinActionsHidden(true);
      if (err) {
        err.textContent = directMobile
          ? 'Continuing with Google\u2026'
          : 'Google popup sign-in could not open. Trying another sign-in method.';
        err.classList.add('show');
      }
      return fbAuth.signInWithRedirect(provider).catch(function () {
        clearGoogleRedirect();
        showGoogleBlockedSheet(recoveryMsg);
      });
    }
    function onPopupError(e) {
      var code = e && e.code;
      if (isPopupBlockedCode(code)) {
        if (canUseSameOriginRedirect()) {
          redirectGoogle();
        } else {
          showGoogleBlockedSheet();
        }
        return;
      }
      failGoogle(e);
    }
    // Mobile + same-origin authDomain (e.g. subx.it with sameOriginAuth): go
    // straight to same-tab signInWithRedirect. No popup is reserved and
    // signInWithPopup is never called. redirectGoogle() keeps the same-origin
    // guard and the fail-closed single-attempt sessionStorage guard.
    if (canUseSameOriginRedirect() && isMobileSignInBrowser()) {
      redirectGoogle(true);
      return;
    }
    // Reserve the popup window synchronously inside this tap gesture (see
    // reserveGooglePopupForTap). Never run an auto-redirect timer so Safari
    // users have time to tap Allow.
    var attempt = { reserved: null };
    googlePopupInFlight = true;
    googlePopupActive = attempt;
    setGooglePopupButtonsDisabled(true);
    var releaseReservedPopup = reserveGooglePopupForTap(attempt);
    var popupPromise;
    try {
      popupPromise = fbAuth.signInWithPopup(provider);
    } catch (syncErr) {
      releaseReservedPopup();
      endGooglePopupAttempt(attempt);
      throw syncErr;
    }
    Promise.resolve(popupPromise).then(function (cred) {
      releaseReservedPopup();
      endGooglePopupAttempt(attempt);
      return finishGoogle(cred);
    }).catch(function (e) {
      releaseReservedPopup();
      endGooglePopupAttempt(attempt);
      return onPopupError(e);
    });
  }

  // Clear account-bound notices on sign-out. This module is shared with forked rooms
  // and keeps the core factory.js within its byte budget.
  (function () {
    if (typeof MutationObserver === 'undefined' || !document || !document.documentElement) return;
    var noticeIds = {
      'thoughts-compose-err': 1, 'chat-compose-err': 1, 'stories-composer-err': 1,
      'nest-add-err': 1, 'name-prompt-err': 1, 'profile-edit-err': 1
    };
    var attached = false;
    var active = false;
    var observer = null;
    var settling = false;

    function signedIn() { return !!(host.fbAuth && host.fbAuth.currentUser); }
    function isToast(el) {
      return el.parentNode === document.body && el.tagName === 'DIV' &&
        el.getAttribute('role') === 'status' && el.style &&
        el.style.position === 'fixed' && el.style.bottom === '24px';
    }
    function preserve(text) {
      return /^(Feed: |Nest: |Feed is not connected\.|Chat is not connected\.|Chat is not enabled|Sign-in is unavailable|Sign in to )/.test(text) ||
        // Suspension explains why the member is about to be signed out.
        /account is suspended\./i.test(text);
    }
    function accountOnly(text) {
      return /Verify your email/i.test(text) ||
        /^(Posted\.|Display name saved\.|Profile saved\.|Blocked\. Their posts are hidden for you\.|Story is up for 24 hours\.|Story removed\.|Could not post\.|Could not update follow\.|Could not send\.)$/.test(text);
    }
    function clearText(el) {
      if (el.textContent) el.textContent = '';
    }
    function guard(el) {
      if (!el || el.nodeType !== 1 || signedIn()) return;
      if (noticeIds[el.id] || isToast(el)) {
        if (accountOnly(el.textContent || '')) {
          if (isToast(el)) el.remove();
          else clearText(el);
        }
      } else if ((el.id === 'name-prefix-nudge' || el.id === 'early-welcome') && !el.hidden) {
        el.hidden = true;
      }
    }
    function clearAll() {
      Object.keys(noticeIds).forEach(function (id) {
        var el = document.getElementById(id);
        if (el && !preserve(el.textContent || '')) clearText(el);
      });
      ['name-prefix-nudge', 'name-prompt', 'early-welcome'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el && !el.hidden) el.hidden = true;
      });
      if (document.body) {
        Array.prototype.slice.call(document.body.children).forEach(function (el) {
          if (isToast(el)) el.remove();
        });
      }
    }
    function attach() {
      var auth = host.fbAuth;
      if (attached || !auth || typeof auth.onAuthStateChanged !== 'function') return;
      attached = true;
      ensureJoinAuthCss();
      active = !!auth.currentUser;
      var bound = new Map();
      var watchedSelector = Object.keys(noticeIds).concat(['name-prefix-nudge', 'early-welcome'])
        .map(function (id) { return '#' + id; }).join(',');

      function bind(el, kind) {
        if (!el || el.nodeType !== 1) return;
        var previous = bound.get(el);
        if (previous === 'notice' || previous === kind) return;
        bound.set(el, kind);
        if (kind === 'notice') {
          observer.observe(el, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['hidden'] });
        } else {
          // Only direct children: enough to discover notices created later in this container.
          observer.observe(el, { childList: true, subtree: false });
        }
      }
      function syncWatch() {
        if (bound.size) {
          var detached = false;
          bound.forEach(function (kind, el) { if (!el.isConnected) detached = true; });
          if (detached) {
            var pending = observer.takeRecords();
            observer.disconnect();
            bound.clear();
            if (pending.length) queueMicrotask(function () { onMutations(pending); });
          }
        }
        if (document.body) bind(document.body, 'children');
        else bind(document.documentElement, 'children');

        var compose = document.getElementById('thoughts-compose-wrap');
        bind(compose, 'children');
        if (compose && compose.parentNode && compose.parentNode.nodeType === 1) bind(compose.parentNode, 'children');
        ['chat-thread-view', 'nav-nests', 'nav-nest-form', 'stories-composer', 'name-prompt'].forEach(function (id) {
          var container = document.getElementById(id);
          if (!container) return;
          bind(container, 'children');
          if (id === 'nav-nests' || id === 'stories-composer') {
            // These notices sit one level below their container.
            Array.prototype.forEach.call(container.children, function (child) {
              if (id === 'stories-composer' || (child.id !== 'nav-nests-items')) bind(child, 'children');
            });
          }
        });
        var nav = document.querySelector('.sidebar nav');
        if (nav) {
          bind(nav, 'children');
          var mainUl = nav.querySelector('ul');
          if (mainUl) {
            bind(mainUl, 'children');
            if (mainUl.parentNode) bind(mainUl.parentNode, 'children');
          }
        }
        document.querySelectorAll(watchedSelector).forEach(function (el) {
          bind(el, 'notice');
          if (el.parentNode && el.parentNode.nodeType === 1) bind(el.parentNode, 'children');
        });
        document.querySelectorAll('.profile-edit-card').forEach(function (el) { bind(el, 'children'); });
      }
      function clearVerifiedNotices() {
        var current = host.fbAuth && host.fbAuth.currentUser;
        if (!current || !current.emailVerified) return;
        Object.keys(noticeIds).forEach(function (id) {
          var el = document.getElementById(id);
          if (el && /Verify your email/i.test(el.textContent || '')) clearText(el);
        });
        if (document.body) {
          Array.prototype.slice.call(document.body.children).forEach(function (el) {
            if (isToast(el) && /Verify your email/i.test(el.textContent || '')) el.remove();
          });
        }
      }
      var onMutations = function (records) {
        var structural = records.some(function (r) {
          return r.type === 'childList' && Array.prototype.some.call(r.addedNodes || [], function (n) { return n.nodeType === 1; }) ||
            (r.type === 'childList' && r.removedNodes && Array.prototype.some.call(r.removedNodes, function (n) { return bound.has(n); }));
        });
        if (structural) syncWatch();
        if (signedIn()) return;
        records.forEach(function (r) {
          var target = r.target && r.target.nodeType === 3 ? r.target.parentNode : r.target;
          var nodes = [target].concat(Array.prototype.slice.call(r.addedNodes || []));
          Array.prototype.forEach.call(r.addedNodes || [], function (n) {
            if (n.nodeType === 1 && n.querySelectorAll) {
              Array.prototype.push.apply(nodes, n.querySelectorAll(watchedSelector));
            }
          });
          nodes.forEach(function (el) {
            if (settling && el && el.nodeType === 1 && noticeIds[el.id] && !preserve(el.textContent || '')) clearText(el);
            else if (settling && el && el.nodeType === 1 && isToast(el)) el.remove();
            else guard(el);
          });
        });
      };
      observer = new MutationObserver(onMutations);
      syncWatch();
      if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', syncWatch, { once: true });
      auth.onAuthStateChanged(function (user) {
        syncWatch();
        if (user) {
          active = true; settling = false;
          // The core listener only writes a verification notice for unverified users.
          // A verified account must not inherit the previous account's notice.
          if (user.emailVerified) {
            clearVerifiedNotices();
            Promise.resolve().then(function () {
              syncWatch();
              clearVerifiedNotices();
            });
          }
          return;
        }
        var transitioned = active;
        active = false;
        if (transitioned) clearAll();
        Object.keys(noticeIds).forEach(function (id) { guard(document.getElementById(id)); });
        if (transitioned) {
          // Include notices written by teardown listeners later in the same auth event.
          settling = true;
          Promise.resolve().then(function () {
            syncWatch();
            onMutations(observer.takeRecords());
            Object.keys(noticeIds).forEach(function (id) { guard(document.getElementById(id)); });
            settling = false;
          });
        }
      });
    }
    host.attachAccountNoticeCleanup = attach;
    attach();
    if (!attached && host.authPersistPromise && typeof host.authPersistPromise.then === 'function') {
      host.authPersistPromise.then(attach, function () {});
    }
  })();

  function handleRedirectResult() {
    if (host.attachAccountNoticeCleanup) host.attachAccountNoticeCleanup();
    var fbAuth = host.fbAuth;
    if (!fbAuth) return Promise.resolve();
    if (peekGoogleRedirect()) setAuthPendingAttr(true);
    return fbAuth.getRedirectResult().then(function (cred) {
      var u = cred && cred.user;
      if (u) {
        clearGoogleRedirect();
        hideGoogleBlockedSheet();
        if (!host.accountsOpen() && u.uid !== host.ADMIN_UID) return fbAuth.signOut();
        if (host.fbDb) {
          return host.ensurePublicProfile(u, '', {
            provider: 'google',
            createdAt: firebase.firestore.FieldValue.serverTimestamp()
          });
        }
        return;
      }
      // Empty result after a pending redirect: do not retry or redirect again.
      if (peekGoogleRedirect() && !(fbAuth && fbAuth.currentUser)) {
        clearGoogleRedirect();
        showGoogleBlockedSheet(
          (canUseSameOriginRedirect() && isMobileSignInBrowser())
            ? GOOGLE_REDIRECT_RECOVERY_MSG
            : GOOGLE_BLOCKED_MSG
        );
        host.setAuthOpenWhenReady(true);
      }
    }).catch(function (e) {
      console.warn('redirect result', e);
      clearGoogleRedirect();
      if (fbAuth && fbAuth.currentUser) return;
      showGoogleBlockedSheet();
      var el = document.getElementById('cv-login-err');
      var msg = authErrorMessage(e, 'Google sign-in failed.');
      if (el) { el.textContent = msg; el.classList.add('show'); }
      host.setAuthOpenWhenReady(true);
    });
  }


  function authErrorMessage(e, fallback) {
    var code = (e && e.code) || '';
    if (code === 'auth/wrong-password' || code === 'auth/invalid-credential' || code === 'auth/invalid-login-credentials' || code === 'auth/user-not-found') {
      return 'That email or password is not right. Try again, reset your password, or use Continue with Google.';
    }
    if (code === 'auth/too-many-requests') return 'Too many tries. Wait a few minutes and try again.';
    if (code === 'auth/network-request-failed' || /network/i.test(code)) return 'Could not reach the sign-in service. Check your connection and try again.';
    return fallback || 'Sign-in failed. Try again.';
  }
  function offersGoogleOn(code) {
    return code === 'auth/email-already-in-use' || code === 'auth/invalid-credential' || code === 'auth/invalid-login-credentials' || code === 'auth/wrong-password' || code === 'auth/user-not-found';
  }
  function inAppBrowserName() {
    var ua = (typeof navigator !== 'undefined' && navigator.userAgent) || '';
    if (/Instagram/i.test(ua)) return 'Instagram';
    if (/\bTwitter\b|\bTweetie\b|X\/\d/i.test(ua)) return 'X';
    if (/FBAN|FBAV|FB_IAB|FBIOS/i.test(ua)) return 'Facebook';
    return '';
  }
  function ensureInAppNote() {
    var panel = document.getElementById('cv-panel-login');
    var name = inAppBrowserName();
    var note = document.getElementById('cv-inapp-note');
    if (!name) {
      if (note) note.hidden = true;
      return;
    }
    if (!note) {
      note = document.createElement('p');
      note.id = 'cv-inapp-note';
      note.className = 'conv-modal-note';
      note.setAttribute('role', 'status');
    }
    note.textContent = 'Google sign-in may not work inside ' + name + '. Open in your browser, or use email.';
    note.hidden = false;
    if (panel && note.parentNode !== panel) panel.insertBefore(note, panel.firstChild);
    toggleEmailAuth(true);
  }
  function ensureForgotPasswordLink(emailBox) {
    if (!emailBox) return;
    var forgot = document.getElementById('cv-forgot-pw');
    if (!forgot) {
      forgot = document.createElement('button');
      forgot.id = 'cv-forgot-pw';
      forgot.type = 'button';
      forgot.className = 'conv-email-toggle';
      forgot.textContent = 'Forgot password?';
      forgot.addEventListener('click', onForgotPassword);
    }
    if (forgot.parentNode !== emailBox) emailBox.appendChild(forgot);
  }
  function onForgotPassword(e) {
    if (e && e.preventDefault) e.preventDefault();
    var email = ((document.getElementById('cv-login-email') && document.getElementById('cv-login-email').value) ||
      (document.getElementById('cv-reg-email') && document.getElementById('cv-reg-email').value) || '').trim();
    var err = document.getElementById('cv-login-err') || document.getElementById('cv-reg-err');
    function show(msg) {
      if (!err) return;
      err.textContent = msg;
      err.classList.add('show');
    }
    if (!email) { show('Enter your email first.'); return; }
    var fbAuth = host.fbAuth;
    if (!fbAuth || typeof fbAuth.sendPasswordResetEmail !== 'function') { show('Auth is not ready.'); return; }
    fbAuth.sendPasswordResetEmail(email).then(function () {
      show('If an account exists for that email, a reset message is on its way.');
    }).catch(function (e2) {
      var code = (e2 && e2.code) || '';
      if (code === 'auth/user-not-found' || code === 'auth/invalid-email') {
        show('If an account exists for that email, a reset message is on its way.');
        return;
      }
      show(authErrorMessage(e2, 'If an account exists for that email, a reset message is on its way.'));
    });
  }
  function switchToSignInForm(email, pw) {
    var login = document.getElementById('cv-panel-login');
    var reg = document.getElementById('cv-panel-register');
    if (login) login.style.display = '';
    if (reg) reg.style.display = 'none';
    toggleEmailAuth(true);
    var emailIn = document.getElementById('cv-login-email');
    var pwIn = document.getElementById('cv-login-pw');
    if (emailIn) emailIn.value = email || '';
    if (pwIn) pwIn.value = pw || '';
    var emailBox = document.getElementById('cv-email-signin');
    ensureForgotPasswordLink(emailBox);
  }
  function showContinueGoogle(errEl, msg) {
    if (errEl && msg) {
      errEl.textContent = msg;
      errEl.classList.add('show');
    }
    var hostEl = errEl && errEl.parentNode;
    var btn = document.getElementById('cv-continue-google');
    if (!btn) {
      btn = document.createElement('button');
      btn.id = 'cv-continue-google';
      btn.type = 'button';
      btn.className = 'conv-google-btn';
      btn.textContent = 'Continue with Google';
      btn.addEventListener('click', function () {
        var regAge = document.getElementById('cv-reg-age');
        var gAge = document.getElementById('cv-google-age');
        if (regAge && regAge.checked && gAge && !gAge.checked) gAge.checked = true;
        onGoogleClick();
      });
    }
    btn.hidden = false;
    if (hostEl && btn.parentNode !== hostEl) {
      if (errEl && errEl.nextSibling) hostEl.insertBefore(btn, errEl.nextSibling);
      else if (hostEl) hostEl.appendChild(btn);
    }
  }
  function switchToSignInAndTry(email, pw, errEl) {
    switchToSignInForm(email, pw);
    var fbAuth = host.fbAuth;
    var loginErr = document.getElementById('cv-login-err') || errEl;
    showContinueGoogle(loginErr);
    if (!fbAuth) {
      if (loginErr) { loginErr.textContent = 'Auth is not ready.'; loginErr.classList.add('show'); }
      return Promise.resolve();
    }
    host.markAuthLand();
    return fbAuth.signInWithEmailAndPassword(email, pw).catch(function (e) {
      var code = (e && e.code) || '';
      if (loginErr) {
        loginErr.textContent = authErrorMessage(e, 'Sign-in failed. Try again.');
        loginErr.classList.add('show');
      }
      if (offersGoogleOn(code)) showContinueGoogle(loginErr);
    });
  }
  function handleEmailAlreadyInUse(email, pw, errEl) {
    var fbAuth = host.fbAuth;
    var lookup = (fbAuth && typeof fbAuth.fetchSignInMethodsForEmail === 'function')
      ? Promise.resolve().then(function () { return fbAuth.fetchSignInMethodsForEmail(email); })
      : Promise.reject(new Error('unavailable'));
    return lookup.then(function (methods) {
      var list = Array.isArray(methods) ? methods : [];
      var hasGoogle = list.indexOf('google.com') !== -1;
      if (hasGoogle) {
        switchToSignInForm(email, pw);
        showContinueGoogle(document.getElementById('cv-login-err') || errEl, 'This email signs in with Google.');
        return;
      }
      return switchToSignInAndTry(email, pw, errEl);
    }).catch(function () {
      return switchToSignInAndTry(email, pw, errEl);
    });
  }

  function onEmailLogin() {
    var err = document.getElementById('cv-login-err');
    var fbAuth = host.fbAuth;
    host.runWithAuth(err, function () {
      host.authPersistPromise.then(function () {
      var email = (document.getElementById('cv-login-email').value || '').trim();
      var pw = document.getElementById('cv-login-pw').value || '';
      err.textContent = '';
      host.markAuthLand();
      fbAuth.signInWithEmailAndPassword(email, pw).catch(function (e) {
        var code = (e && e.code) || '';
        err.textContent = authErrorMessage(e, 'Sign-in failed. Try again.');
        err.classList.add('show');
        if (offersGoogleOn(code)) showContinueGoogle(err);
      });
      });
    });
  }
  // Display-name cleaning (Aegis K1 + Juno K2): NFKC, drop every Default_Ignorable_Code_Point
  // (incl. U+115F, U+1160, U+3164), but keep a U+200D that joins emoji: kept only when the
  // nearest character on each side, skipping emoji modifiers and variation selectors, is
  // Extended_Pictographic. Every other U+200D (e.g. between letters) is dropped.
  // U+FE0F is kept only directly after an Extended_Pictographic character. U+2800 (braille
  // blank) is treated as blank and dropped. Then trim.
  function cleanDisplayName(raw) {
    var chars = Array.from(String(raw || '').normalize('NFKC'));
    var picto = /\p{Extended_Pictographic}/u;
    var ignorable = /\p{Default_Ignorable_Code_Point}/u;
    function isSkip(ch) {
      var cp = ch.codePointAt(0);
      return (cp >= 0x1F3FB && cp <= 0x1F3FF) || cp === 0xFE0E || cp === 0xFE0F;
    }
    function emojiSide(i, step) {
      var j = i + step;
      while (j >= 0 && j < chars.length && isSkip(chars[j])) j += step;
      return j >= 0 && j < chars.length && picto.test(chars[j]);
    }
    var out = '';
    for (var i = 0; i < chars.length; i++) {
      var ch = chars[i];
      if (ch === '\u200D') {
        if (emojiSide(i, -1) && emojiSide(i, 1)) out += ch;
        continue;
      }
      if (ch === '\uFE0F') {
        if (i > 0 && picto.test(chars[i - 1])) out += ch;
        continue;
      }
      if (ch === '\u2800') continue;
      if (ignorable.test(ch)) continue;
      out += ch;
    }
    return out.trim();
  }

  // Comparison skeleton (Aegis K1): the cleaned name without U+200D and U+FE0F, used for the
  // reserved-name check only. The display name keeps the cleaned form.
  function nameSkeleton(name) {
    return String(name || '').replace(/[\u200D\uFE0F]/g, '');
  }

  function onRegister() {
    if (typeof host.isLiveUser === 'function' && host.isLiveUser()) {
      if (typeof host.closeAuth === 'function') host.closeAuth();
      return;
    }
    var err = document.getElementById('cv-reg-err');
    var fbAuth = host.fbAuth;
    host.runWithAuth(err, function () {
      host.authPersistPromise.then(function () {
      var name = cleanDisplayName(document.getElementById('cv-reg-name').value || '');
      var email = (document.getElementById('cv-reg-email').value || '').trim();
      var pw = document.getElementById('cv-reg-pw').value || '';
      var age = document.getElementById('cv-reg-age');
      if (!host.accountsOpen()) { err.textContent = host.ACC_CLOSED; err.classList.add('show'); return; }
      if (!age || !age.checked) {
        err.textContent = host.ageGateMessage();
        err.classList.add('show');
        return;
      }
      if (!name) {
        err.textContent = 'Enter a display name.';
        err.classList.add('show');
        return;
      }
      if (name && !host.nameOk(nameSkeleton(name))) {
        err.textContent = 'That display name is reserved.';
        err.classList.add('show');
        return;
      }
      if (!email || pw.length < 6) { err.textContent = 'Email and a password of at least 6 characters.'; err.classList.add('show'); return; }
      err.textContent = '';
      host.markAuthLand();
      if (typeof host.setPendingName === 'function') host.setPendingName(name);
      fbAuth.createUserWithEmailAndPassword(email, pw).then(function (cred) {
        cred.user.sendEmailVerification().catch(function () {});
        return host.ensurePublicProfile(cred.user, name, {
          createdAt: firebase.firestore.FieldValue.serverTimestamp()
        }).then(function () {
          host.composeErr('Account created. Verify your email before posting.');
        });
      }).catch(function (e) {
        if (typeof host.setPendingName === 'function') host.setPendingName('');
        if (e && e.code === 'auth/email-already-in-use') {
          return handleEmailAlreadyInUse(email, pw, err);
        }
        err.textContent = authErrorMessage(e, 'Could not create account.');
        err.classList.add('show');
      });
      });
    });
  }

  host._installed = true;
  host.install({
    ensureJoinAuthLayout: ensureJoinAuthLayout,
    ensureInAppNote: ensureInAppNote,
    toggleEmailAuth: toggleEmailAuth,
    onEmailLogin: onEmailLogin,
    onRegister: onRegister,
    onGoogleClick: onGoogleClick,
    handleRedirectResult: handleRedirectResult
  });
})();
