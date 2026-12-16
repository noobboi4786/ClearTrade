/* Display currency for the whole app.
 *
 * The paper account and every stored price are kept in US dollars on the server.
 * This file turns dollar amounts into the learner's chosen currency for display
 * (CT_FX.fmt) and turns what they type back into dollars (CT_FX.toUsd).
 * The choice is remembered in this browser.
 */
const CT_FX = (() => {
  // code, name, locale used for number formatting
  const LIST = [
    ["USD", "US dollar", "en-US"], ["EUR", "Euro", "de-DE"], ["GBP", "British pound", "en-GB"],
    ["INR", "Indian rupee", "en-IN"], ["JPY", "Japanese yen", "en-JP"], ["CAD", "Canadian dollar", "en-CA"],
    ["AUD", "Australian dollar", "en-AU"], ["NZD", "New Zealand dollar", "en-NZ"], ["CHF", "Swiss franc", "de-CH"],
    ["CNY", "Chinese yuan", "zh-CN"], ["HKD", "Hong Kong dollar", "en-HK"], ["SGD", "Singapore dollar", "en-SG"],
    ["KRW", "South Korean won", "ko-KR"], ["TWD", "Taiwan dollar", "zh-TW"], ["THB", "Thai baht", "th-TH"],
    ["MYR", "Malaysian ringgit", "ms-MY"], ["IDR", "Indonesian rupiah", "id-ID"], ["PHP", "Philippine peso", "en-PH"],
    ["AED", "UAE dirham", "en-AE"], ["SAR", "Saudi riyal", "en-SA"], ["ILS", "Israeli shekel", "en-IL"],
    ["TRY", "Turkish lira", "tr-TR"], ["ZAR", "South African rand", "en-ZA"], ["BRL", "Brazilian real", "pt-BR"],
    ["MXN", "Mexican peso", "es-MX"], ["SEK", "Swedish krona", "sv-SE"], ["NOK", "Norwegian krone", "nb-NO"],
    ["DKK", "Danish krone", "da-DK"], ["PLN", "Polish zloty", "pl-PL"], ["CZK", "Czech koruna", "cs-CZ"],
    ["HUF", "Hungarian forint", "hu-HU"],
  ];
  const KEY = "cleartrade_currency";
  let rates = { USD: 1 };           // units of each currency per 1 US dollar
  let live = false;
  let code = localStorage.getItem(KEY) || "USD";
  if (!LIST.some(c => c[0] === code)) code = "USD";
  const listeners = [];
  const fmtCache = {};

  // The currency actually in use: falls back to USD while no exchange rate is known.
  const effective = () => (rates[code] ? code : "USD");
  const rate = () => rates[effective()] || 1;
  const localeOf = c => (LIST.find(x => x[0] === c) || LIST[0])[2] + "-u-nu-latn";

  function formatter(c, decimals) {
    const k = c + "|" + decimals;
    if (!fmtCache[k]) {
      const opts = { style: "currency", currency: c };
      if (decimals !== undefined) { opts.minimumFractionDigits = decimals; opts.maximumFractionDigits = decimals; }
      fmtCache[k] = new Intl.NumberFormat(localeOf(c), opts);
    }
    return fmtCache[k];
  }

  const api = {
    LIST,
    get code() { return effective(); },
    get chosen() { return code; },
    get live() { return live; },
    rate,
    localeOf,
    fromUsd: v => Number(v) * rate(),
    toUsd: v => Number(v) / rate(),
    // Format an amount that is already in the display currency.
    fmtLocal: (v, decimals) => formatter(effective(), decimals).format(Number(v)),
    // Format a dollar amount in the display currency.
    fmt: (usd, decimals) => api.fmtLocal(api.fromUsd(usd), decimals),
    // Just the symbol, e.g. "$", "₹", "€".
    symbol: () => formatter(effective()).formatToParts(0).find(p => p.type === "currency")?.value || effective(),

    async load() {
      try {
        const res = await fetch("/api/fx");
        if (!res.ok) throw new Error("fx " + res.status);
        const data = await res.json();
        const before = api.code;
        rates = { USD: 1, ...(data.rates || {}) };
        live = !!data.live;
        if (api.code !== before) emit(before, rates[before] || 1);
      } catch (e) { /* keep what we have: amounts show in dollars until rates arrive */ }
    },

    set(next) {
      if (!LIST.some(c => c[0] === next) || next === code) return;
      const oldCode = api.code, oldRate = rate();
      code = next;
      localStorage.setItem(KEY, code);
      emit(oldCode, oldRate);
    },

    // fn(oldCode, oldRate) runs after the currency (or its rate) changes.
    onChange(fn) { listeners.push(fn); },
  };

  function emit(oldCode, oldRate) {
    listeners.forEach(fn => { try { fn(oldCode, oldRate); } catch (e) { console.error(e); } });
  }

  setInterval(() => api.load(), 30 * 60 * 1000);
  return api;
})();
