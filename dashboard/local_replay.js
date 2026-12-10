/* Archive adapter. The Python exporter supplies cumulative costs from the trained forecast. */
function archiveSchedule(snapshot, input) {
  const origin = Date.parse(snapshot.forecast.origin);
  const hour = 3600000;
  const first = (Date.parse(input.earliest) - origin) / hour;
  const last = (Date.parse(input.deadline) - origin) / hour;
  const energy = input.energy_kwh;
  const power = input.power_kw;
  const duration = energy / power;
  if (
    !Number.isFinite(duration) ||
    !(energy > 0 && power > 0) ||
    !Number.isInteger(first) ||
    first < 0 ||
    last > 24 ||
    last <= first ||
    duration > last - first
  ) {
    throw new Error(
      "Choose positive energy and power and a window long enough for the workload.",
    );
  }
  const prefix = snapshot.cumulative_unit_emissions;
  const windows = [];
  for (let i = first; i + duration <= last; i++) {
    const wholeEnd = i + Math.floor(duration);
    const fraction = duration - Math.floor(duration);
    const remainder =
      fraction > 0 ? fraction * (prefix[wholeEnd + 1] - prefix[wholeEnd]) : 0;
    windows.push({
      offset: i,
      start: new Date(origin + hour * i).toISOString(),
      completion: new Date(origin + hour * (i + duration)).toISOString(),
      emissions_g: power * (prefix[wholeEnd] - prefix[i] + remainder),
    });
  }
  if (!windows.length) throw new Error("No feasible start.");
  const baseline = windows[0];
  windows.sort((a, b) => a.emissions_g - b.emissions_g || a.offset - b.offset);
  return {
    recommended: windows[0],
    earliest_feasible: baseline,
    savings_g: baseline.emissions_g - windows[0].emissions_g,
    alternatives: windows.slice(1, 4),
  };
}

async function archiveRequest(route, options) {
  const snapshot = JSON.parse(
    document.getElementById("archived-data").textContent,
  );
  try {
    const data =
      route === "/snapshot"
        ? snapshot
        : archiveSchedule(snapshot, JSON.parse(options.body));
    return { ok: true, json: async () => data };
  } catch (error) {
    return { ok: false, json: async () => ({ detail: error.message }) };
  }
}
