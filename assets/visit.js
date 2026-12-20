// Counts a page visit for RunwayCheck's own statistics: sends the page's path (never the query string), the other website the
// visitor came from (its address only), and a campaign tag if the link had one, to the lookup service, which stores them with
// an anonymous code that changes every day. No cookies, nothing stored in the browser. Not sent if the browser asks not to be
// tracked (Global Privacy Control or Do Not Track), and only on runwaycheck.co.uk itself. See the privacy page.
(function () {
  try {
    if (navigator.globalPrivacyControl || navigator.doNotTrack === "1" || window.doNotTrack === "1") return;
    if (!/^(www\.)?runwaycheck\.co\.uk$/.test(location.hostname)) return;
    var r = "";
    try { if (document.referrer) { var h = new URL(document.referrer).hostname; if (!/(^|\.)runwaycheck\.co\.uk$/.test(h)) r = h; } } catch (e) {}
    var q = new URLSearchParams(location.search), ref = (q.get("ref") || q.get("utm_source") || "").slice(0, 40);
    var u = "https://api.runwaycheck.co.uk/visit?p=" + encodeURIComponent(location.pathname.slice(0, 80)) +
      (r ? "&r=" + encodeURIComponent(r) : "") + (ref ? "&ref=" + encodeURIComponent(ref) : "");
    fetch(u, { mode: "cors", credentials: "omit", keepalive: true }).catch(function () {});
  } catch (e) {}
})();
