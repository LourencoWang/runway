// Turns a pasted company website or LinkedIn company page into a UK company, through the lookup service's /resolve.
//   RunwayResolve.looksLikeUrl(text)  -> true if the text is a web address (not a company name or number)
//   RunwayResolve.fromText(text)      -> Promise of null (not a web address), { number, name, found_on },
//                                        { choices: [{ number, name, status, created, address }], query } (LinkedIn), or { error }
// Never throws. The service address can be changed with window.RUNWAY_LOOKUP_URL (tests) or the second argument.
(function () {
  "use strict";
  var DEFAULT = "https://api.runwaycheck.co.uk";
  // a web address: has a dot, no spaces, and either starts with http(s):// or www., or is a host name with a known-looking ending
  function looksLikeUrl(text) {
    var t = String(text || "").trim();
    if (!t || /\s/.test(t) || t.length > 500) return false;
    if (/^https?:\/\//i.test(t) || /^www\./i.test(t)) return true;
    if (/^([A-Za-z]{2}\d{6}|\d{1,8})$/.test(t)) return false;   // a company number
    return /^([a-z0-9-]+\.)+[a-z]{2,24}(:\d+)?([\/?#]\S*)?$/i.test(t) && /[a-z]/i.test(t.split(".").pop());
  }
  async function fromText(text, base) {
    if (!looksLikeUrl(text)) return null;
    var api = base || window.RUNWAY_LOOKUP_URL || DEFAULT, r, d;
    try {
      r = await fetch(api + "/resolve?url=" + encodeURIComponent(String(text).trim()));
      d = await r.json();
    } catch (e) {
      return { error: "RunwayCheck's lookup service didn't answer. Try again in a minute, or search by the company's name." };
    }
    if (r.ok && d && d.number) return { number: d.number, name: d.name || null, found_on: d.found_on || null };
    if (r.ok && d && Array.isArray(d.choices)) {
      if (!d.choices.length) return { error: "No UK company matched the name in that LinkedIn address. Search by the company's name instead." };
      return { choices: d.choices, query: d.query || "", more: !!d.more };
    }
    if (r.status === 404 && (!d || !d.error || d.error === "Not found")) return { error: "Reading company websites isn't available yet. Search by the company's name instead." };
    return { error: (d && d.error) || "That link didn't lead to a company. Search by the company's name instead." };
  }
  window.RunwayResolve = { looksLikeUrl: looksLikeUrl, fromText: fromText };
})();
