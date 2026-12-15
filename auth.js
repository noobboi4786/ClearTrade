/* ClearTrade auth helper — shared by login.html, landing.html and the trading desk.
 * Needs the Supabase library first:  <script src="https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2"></script>
 *
 * Sessions last ONE DAY from the moment of login. Supabase itself keeps the user signed in with
 * short-lived tokens that refresh automatically; on top of that we stamp the login time and sign
 * the user out once 24 hours have passed (see SESSION_MS).
 */
(function () {
  const SESSION_MS = 24 * 60 * 60 * 1000;          // 1 day
  const K_LOGIN_AT = "ct_login_at";                // when this login started (ms)
  const K_ROW_ID = "ct_session_row";               // id of our row in public.user_sessions

  let client = null;
  let configured = false;
  let ready = null;

  function init() {
    if (ready) return ready;
    ready = (async () => {
      try {
        const cfg = await (await fetch("/api/config")).json();
        if (cfg.url && cfg.anon_key && window.supabase) {
          client = window.supabase.createClient(cfg.url, cfg.anon_key, {
            auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "implicit" },
          });
          configured = true;
        }
      } catch (e) { console.warn("ClearTrade auth: could not load config", e); }
      return client;
    })();
    return ready;
  }

  const loginAt = () => Number(localStorage.getItem(K_LOGIN_AT) || 0);
  const expiresAt = () => loginAt() + SESSION_MS;

  async function getSession() {
    await init();
    if (!client) return null;
    const { data } = await client.auth.getSession();
    return data.session || null;
  }

  /** True only when Supabase has a session AND it is under 24h old. Signs out stale sessions. */
  async function hasValidSession() {
    const session = await getSession();
    if (!session) return false;
    // A brand-new sign-in (e.g. coming back from Google) starts a fresh 24h window, even if an
    // old stamp is lying around. A session with no stamp is dated from when Supabase says it began.
    const signedInAt = new Date(session.user.last_sign_in_at || 0).getTime() || Date.now();
    const fresh = Date.now() - signedInAt < 5 * 60 * 1000;
    if (!loginAt() || (Date.now() > expiresAt() && fresh)) {
      localStorage.setItem(K_LOGIN_AT, String(fresh ? Date.now() : signedInAt));
      localStorage.removeItem(K_ROW_ID);
    }
    if (Date.now() > expiresAt()) { await signOut(true); return false; }
    return true;
  }

  /** Call right after a fresh sign-in: stamps the 24h window and records it in the database. */
  async function recordLogin(session) {
    await init();
    if (!client || !session) return;
    if (loginAt() && Date.now() < expiresAt() && localStorage.getItem(K_ROW_ID)) return;   // already recorded
    const startedAt = loginAt() && Date.now() < expiresAt() ? loginAt() : Date.now();
    localStorage.setItem(K_LOGIN_AT, String(startedAt));
    const user = session.user;
    const meta = user.user_metadata || {};
    const provider = (user.app_metadata && user.app_metadata.provider) || "email";

    // Profile row (created by a trigger on signup; upsert keeps it fresh and covers older users).
    const { error: pErr } = await client.from("profiles").upsert({
      id: user.id,
      email: user.email,
      full_name: meta.full_name || meta.name || null,
      avatar_url: meta.avatar_url || meta.picture || null,
      provider,
      last_login_at: new Date(startedAt).toISOString(),
    });
    if (pErr) console.warn("profiles upsert:", pErr.message);

    // One row per login, with the 1-day expiry.
    const { data, error } = await client.from("user_sessions").insert({
      user_id: user.id,
      provider,
      user_agent: navigator.userAgent.slice(0, 250),
      started_at: new Date(startedAt).toISOString(),
      expires_at: new Date(startedAt + SESSION_MS).toISOString(),
    }).select("id").single();
    if (error) console.warn("user_sessions insert:", error.message);
    else localStorage.setItem(K_ROW_ID, data.id);
  }

  async function signOut(expired) {
    await init();
    const rowId = localStorage.getItem(K_ROW_ID);
    if (client && rowId) {
      try { await client.from("user_sessions").update({ ended_at: new Date().toISOString() }).eq("id", rowId); } catch (e) {}
    }
    localStorage.removeItem(K_LOGIN_AT);
    localStorage.removeItem(K_ROW_ID);
    if (client) { try { await client.auth.signOut(); } catch (e) {} }
    if (!/\/login/.test(location.pathname)) location.href = "/login" + (expired ? "?expired=1" : "");
  }

  /** Gate for the trading desk. If Supabase isn't configured yet, the desk stays open (dev mode). */
  async function requireLogin() {
    await init();
    if (!configured) { console.warn("Supabase is not configured — login is not enforced."); return { dev: true }; }
    if (!(await hasValidSession())) {
      location.replace("/login?next=" + encodeURIComponent(location.pathname + location.search));
      return null;
    }
    const session = await getSession();
    // Re-check every minute so a day-old session ends even if the tab stays open.
    setInterval(() => { if (Date.now() > expiresAt()) signOut(true); }, 60000);
    return session;
  }

  /* Every call to our own /api sends the signed-in user's token, so the server knows whose data to use.
   * If the server says the token is no longer valid, go back to the login page. */
  const nativeFetch = window.fetch.bind(window);
  const PUBLIC_API = ["/api/config", "/api/quotes", "/api/candles"];
  window.fetch = async function (input, options) {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    const path = url.split("?")[0];
    if (!path.startsWith("/api/") || PUBLIC_API.includes(path)) return nativeFetch(input, options);
    const session = await getSession();
    if (session) {
      const headers = new Headers((options && options.headers) || (typeof input !== "string" && input.headers) || {});
      headers.set("Authorization", "Bearer " + session.access_token);
      options = { ...(options || {}), headers };
    }
    const res = await nativeFetch(input, options);
    if (res.status === 401 && configured && !/\/login/.test(location.pathname)) {
      location.replace("/login?expired=1&next=" + encodeURIComponent(location.pathname + location.search));
    }
    return res;
  };

  window.CT_AUTH = {
    SESSION_MS, init, getSession, hasValidSession, recordLogin, signOut, requireLogin,
    get client() { return client; },
    get configured() { return configured; },
    expiresAt,
  };
})();
