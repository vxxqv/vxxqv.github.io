// This site identifier is public. Only production pages send visit and performance metrics.
(() => {
  if (location.protocol !== "https:" || location.hostname !== "vxxqv.github.io") return;
  if (document.querySelector("script[data-cf-beacon]")) return;

  const beacon = document.createElement("script");
  beacon.type = "module";
  beacon.src = "https://static.cloudflareinsights.com/beacon.min.js";
  beacon.dataset.cfBeacon = JSON.stringify({ token: "32282c135d884cee9395ac475450e34d" });
  document.head.append(beacon);
})();
