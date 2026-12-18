"use strict";

/* Routes
 *   #/<season>/<sport>/<region>              standings for one slice
 *   #/<season>/<sport>/<region>/team/<id>    one team's season
 * An empty hash is the landing page: one link per sport/season/region, so a parent who
 * knows the sport gets to a table in one click and every view is still linkable.
 */

const byId = (id) => document.getElementById(id);
const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};
const cell = (text, className) => el("td", className, text);

/* Data source: Supabase when configured, the local static files otherwise. The anon key is
   public by design; row level security limits it to the two read-only views. */
const CLOUD = (window.VHSL_SUPABASE && window.VHSL_SUPABASE.url) || "";

function apiHeaders() {
  if (!CLOUD) return {};
  return {
    apikey: window.VHSL_SUPABASE.anonKey,
    Authorization: "Bearer " + window.VHSL_SUPABASE.anonKey,
  };
}

/* Local files are the fallback only for `make serve`: on a deploy there are none, so a
   Supabase outage still surfaces instead of quietly serving stale numbers. */
async function localIndex() {
  const response = await fetch("data/index.json?v=" + Date.now());
  if (!response.ok) throw new Error(`${response.status} for data/index.json`);
  return response.json();
}

async function fetchIndex() {
  if (!CLOUD) return localIndex();
  try {
    const response = await fetch(`${CLOUD}/rest/v1/slice_index?select=*`, {
      headers: apiHeaders(),
    });
    if (!response.ok) throw new Error(`${response.status} from Supabase`);
    return { slices: await response.json() };
  } catch (error) {
    return localIndex().catch(() => {
      throw error;
    });
  }
}

async function localSlice(slice) {
  const response = await fetch(`${slice.file}?v=${Date.now()}`);
  if (!response.ok) throw new Error(`${response.status} for ${slice.file}`);
  return response.json();
}

async function fetchSlice(slice) {
  if (!CLOUD) return localSlice(slice);
  const query = new URLSearchParams({
    season: `eq.${slice.season}`,
    sport: `eq.${slice.sport}`,
    region: `eq.${slice.region}`,
    select: "document",
  });
  try {
    const response = await fetch(`${CLOUD}/rest/v1/slice_documents?${query}`, {
      headers: apiHeaders(),
    });
    if (!response.ok) throw new Error(`${response.status} from Supabase`);
    const rows = await response.json();
    if (!rows.length) throw new Error(`no document for ${slice.season} ${slice.sport}`);
    return rows[0].document;
  } catch (error) {
    return localSlice(slice).catch(() => {
      throw error;
    });
  }
}

let SLICES = [];
let DATA = null;      // ratings for the current slice
let CURRENT = null;   // { season, sport, region, file }
let DISTRICT = "all";
let DISTRICT_SLICE = "";  // which slice the filter belongs to

const title = (s) =>
  (s || "").replace(/-/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
const isRpi = () => Boolean(DATA && DATA.rule && DATA.rule.family === "rpi");
const decimals = () => (isRpi() ? 4 : 2);
const rpiLabel = () => {
  const w = (DATA && DATA.rule && DATA.rule.weights) || { wp: 0.4, owp: 0.4, oowp: 0.2 };
  if (!w.owp && !w.oowp) return "Ranked by win rate.";
  return "Ranked by RPI (40% own win rate, 40% opponents', 20% theirs).";
};
const shortRecord = (team) => {
  const { wins, losses, ties } = team.record;
  return ties ? `${wins}–${losses}–${ties}` : `${wins}–${losses}`;
};
const teamById = (id) => (DATA ? DATA.teams.find((t) => t.id === id) : null);
const sliceHash = () => `#/${CURRENT.season}/${CURRENT.sport}/${CURRENT.region}`;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
/* "2026-08-28" -> { weekday: "Fri, Aug 28", long: "Aug 28, 2026" }; built from parts so the
   date never shifts with the visitor's timezone. */
function dateText(iso) {
  const [y, m, d] = String(iso || "").split("-").map(Number);
  if (!y || !m || !d) return { weekday: iso || "", long: iso || "" };
  const date = new Date(y, m - 1, d);
  return {
    weekday: `${WEEKDAYS[date.getDay()]}, ${MONTHS[m - 1]} ${d}`,
    long: `${MONTHS[m - 1]} ${d}, ${y}`,
  };
}

function teamLink(team, name) {
  const link = el("a", "team-link", name || team.name);
  link.href = `${sliceHash()}/team/${team.id}`;
  return link;
}

/* --------------------------------------------------------------- region map */

/* Simplified Virginia outline as [lon, lat] rings (mainland, Eastern Shore), from the public
   US Census boundary via PublicaMundi's us-states.json. Schematic, not to scale. */
const VA_OUTLINE = [[[-75.398,38.013],[-75.244,38.03],[-75.376,37.86],[-75.513,37.8],[-75.595,37.57],[-75.803,37.197],[-75.973,37.121],[-76.028,37.258],[-75.94,37.564],[-75.672,37.953],[-75.398,38.013]],[[-78.35,39.465],[-77.829,39.131],[-77.72,39.322],[-77.567,39.306],[-77.457,39.224],[-77.457,39.076],[-77.249,39.027],[-77.117,38.934],[-77.041,38.791],[-77.128,38.632],[-77.249,38.589],[-77.326,38.446],[-77.282,38.342],[-77.013,38.375],[-76.964,38.216],[-76.614,38.15],[-76.515,38.024],[-76.236,37.888],[-76.362,37.608],[-76.247,37.389],[-76.384,37.285],[-76.4,37.159],[-76.274,37.082],[-76.411,36.962],[-76.619,37.121],[-76.668,37.066],[-76.488,36.951],[-75.995,36.924],[-75.869,36.551],[-79.511,36.54],[-80.294,36.546],[-81.68,36.589],[-83.673,36.6],[-83.137,36.743],[-83.071,36.852],[-82.879,36.891],[-82.868,36.978],[-82.72,37.044],[-82.72,37.121],[-82.353,37.269],[-81.97,37.537],[-81.986,37.455],[-81.849,37.285],[-81.68,37.203],[-81.554,37.208],[-81.362,37.34],[-81.225,37.236],[-80.968,37.291],[-80.513,37.482],[-80.475,37.422],[-80.3,37.51],[-80.294,37.69],[-80.185,37.849],[-79.998,37.997],[-79.922,38.178],[-79.724,38.364],[-79.648,38.594],[-79.478,38.457],[-79.314,38.413],[-79.21,38.495],[-78.996,38.851],[-78.87,38.764],[-78.404,39.169],[-78.35,39.465]]];

function regionMap() {
  const teams = DATA.teams.filter(
    (t) =>
      typeof t.lat === "number" &&
      typeof t.lon === "number" &&
      (DISTRICT === "all" || t.district === DISTRICT)
  );
  if (!teams.length) return null;

  const W = 640;
  const H = 250;
  const PAD = 12;
  const points = VA_OUTLINE.flat();
  const lons = points.map((p) => p[0]);
  const lats = points.map((p) => p[1]);
  const minLon = Math.min(...lons);
  const maxLon = Math.max(...lons);
  const minLat = Math.min(...lats);
  const maxLat = Math.max(...lats);
  const kx = Math.cos((((minLat + maxLat) / 2) * Math.PI) / 180);
  const scale = Math.min(
    (W - 2 * PAD) / ((maxLon - minLon) * kx),
    (H - 2 * PAD) / (maxLat - minLat)
  );
  const offX = (W - (maxLon - minLon) * kx * scale) / 2;
  const offY = (H - (maxLat - minLat) * scale) / 2;
  const x = (lon) => offX + (lon - minLon) * kx * scale;
  const y = (lat) => offY + (maxLat - lat) * scale;

  // Zoom to the region's own schools instead of the whole state, or a Fairfax-sized
  // region collapses into one dot. The state outline still shows through behind them.
  const px = teams.map((t) => x(t.lon));
  const py = teams.map((t) => y(t.lat));
  const pad = 26;
  let bvW = Math.max(Math.max(...px) - Math.min(...px), 40) + 2 * pad;
  let bvH = Math.max(Math.max(...py) - Math.min(...py), 30) + 2 * pad;
  const ratio = W / H;
  if (bvW / bvH < ratio) bvW = bvH * ratio;
  else bvH = bvW / ratio;
  const bvX = (Math.min(...px) + Math.max(...px)) / 2 - bvW / 2;
  const bvY = (Math.min(...py) + Math.max(...py)) / 2 - bvH / 2;
  const unit = bvW / W;

  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `${bvX.toFixed(1)} ${bvY.toFixed(1)} ${bvW.toFixed(1)} ${bvH.toFixed(1)}`);
  svg.setAttribute("role", "img");
  svg.setAttribute(
    "aria-label",
    `Map of Region ${DATA.region} schools; filled dots are playoff qualifiers`
  );
  VA_OUTLINE.forEach((ring) => {
    const path = document.createElementNS(NS, "path");
    path.setAttribute(
      "d",
      ring.map(([lon, lat], i) => `${i ? "L" : "M"}${x(lon).toFixed(1)} ${y(lat).toFixed(1)}`).join(" ") + " Z"
    );
    path.setAttribute("class", "map-outline");
    svg.append(path);
  });
  const hasCut = Boolean(DATA.rule.qualifiers);
  // Qualifiers last so they draw on top of everyone else.
  [...teams]
    .sort((a, b) => Number(Boolean(a.qualifies)) - Number(Boolean(b.qualifies)))
    .forEach((team) => {
      const link = document.createElementNS(NS, "a");
      link.setAttribute("href", `${sliceHash()}/team/${team.id}`);
      const cls = !hasCut ? "pin-team" : team.qualifies ? "pin-qual" : "pin-other";
      link.setAttribute("class", "map-pin " + cls);
      const label = document.createElementNS(NS, "title");
      label.textContent =
        team.name + (team.rating === null ? "" : ` — ${team.rating.toFixed(decimals())}`);
      const hit = document.createElementNS(NS, "circle");
      hit.setAttribute("class", "map-hit");
      hit.setAttribute("cx", x(team.lon).toFixed(1));
      hit.setAttribute("cy", y(team.lat).toFixed(1));
      hit.setAttribute("r", (12 * unit).toFixed(2));
      const dot = document.createElementNS(NS, "circle");
      dot.setAttribute("class", "map-dot");
      dot.setAttribute("cx", x(team.lon).toFixed(1));
      dot.setAttribute("cy", y(team.lat).toFixed(1));
      dot.setAttribute("r", ((!hasCut || team.qualifies ? 4.5 : 3.5) * unit).toFixed(2));
      link.append(label, hit, dot);
      svg.append(link);
    });

  const fig = el("figure", "map-figure");
  fig.append(svg);
  const legend = el("figcaption", "map-legend");
  const item = (cls, text) => {
    const span = el("span", "");
    span.append(el("span", "swatch " + cls), text);
    return span;
  };
  if (hasCut) {
    legend.append(
      item("qual", `Playoff qualifiers (top ${DATA.rule.qualifiers})`),
      item("other", "Not qualifying")
    );
  } else {
    legend.append(item("qual", "Each dot is a school — click one to open its page."));
  }
  fig.append(legend);
  return fig;
}

function landingView() {
  document.title = "VHSL Power Point Rankings";
  const wrap = el("section");
  wrap.append(el("h1", "", "VHSL Power Point Rankings"));
  wrap.append(
    el(
      "p",
      "muted",
      "Choose a sport to see region standings, the playoff cutoff and where each school sits."
    )
  );
  const sports = [...new Set(SLICES.map((s) => s.sport))].sort();
  sports.forEach((sport) => {
    const card = el("div", "sport-card");
    card.append(el("h2", "", title(sport)));
    const list = el("ul", "slice-links");
    SLICES.filter((s) => s.sport === sport)
      .sort((a, b) => b.season.localeCompare(a.season) || a.region.localeCompare(b.region))
      .forEach((s) => {
        const li = el("li");
        const link = el("a", "", `${s.season} · Region ${s.region}`);
        link.href = `#/${s.season}/${s.sport}/${s.region}`;
        const count = s.rated_teams === 1 ? "1 team" : `${s.rated_teams} teams`;
        li.append(link, el("span", "muted", ` — ${count}`));
        list.append(li);
      });
    card.append(list);
    wrap.append(card);
  });
  return wrap;
}

/* ---------------------------------------------------------------- standings */

function standingsView() {
  const wrap = el("section");
  document.title = `Region ${DATA.region} ${title(DATA.sport)} · ${DATA.season} · VHSL Power Point Rankings`;

  const head = el("div", "view-head");
  head.append(el("h1", "", `Region ${DATA.region} ${title(DATA.sport)}`));
  head.append(
    el(
      "p",
      "muted",
      (isRpi() ? rpiLabel() + " " : "Ranked by power-point rating. ") +
        (DATA.rule.counted_games_limit
          ? `Each team's first ${DATA.rule.counted_games_limit} games count.`
          : "Every game counts.")
    )
  );
  head.append(
    el(
      "p",
      "muted",
      (DATA.as_of ? `Updated ${dateText(DATA.as_of).long} · ` : "") +
        "Sources: ArbiterLive and NOVA Sports Live."
    )
  );
  wrap.append(head);

  const districts = ["all", ...[...new Set(DATA.teams.map((t) => t.district).filter(Boolean))].sort()];
  const nav = el("nav", "chips");
  nav.setAttribute("aria-label", "Filter by district");
  districts.forEach((name) => {
    const button = el(
      "button",
      "chip-button" + (DISTRICT === name ? " is-on" : ""),
      name === "all" ? "All districts" : name
    );
    button.type = "button";
    button.setAttribute("aria-pressed", String(DISTRICT === name));
    button.addEventListener("click", () => {
      DISTRICT = name;
      renderRoute();
    });
    nav.append(button);
  });
  wrap.append(nav);

  const map = regionMap();
  if (map) wrap.append(map);

  const rated = DATA.teams.filter((t) => t.rank !== null);
  const provisionalCount = rated.filter((t) => t.provisional).length;
  const allProvisional = rated.length > 0 && provisionalCount === rated.length;
  if (provisionalCount) {
    wrap.append(
      el(
        "p",
        "muted note",
        "Provisional: some opponents' records are missing, so those ratings are a minimum."
      )
    );
  }

  const table = el("table", "standings");
  const thead = el("thead");
  const hr = el("tr");
  const columns = [
    ["#", "num"],
    ["Team", ""],
    ["District", "hide-sm"],
    ["W–L", "num"],
    ["GP", "num hide-sm"],
  ];
  if (!isRpi()) columns.push(["Pts", "num hide-sm"]);
  columns.push(["Rating", "num"], ["Cut", "hide-sm"]);
  columns.forEach(([label, cls]) => {
    const th = el("th", cls, label);
    th.scope = "col";
    hr.append(th);
  });
  thead.append(hr);

  const tbody = el("tbody");
  const rows = DATA.teams.filter((t) => DISTRICT === "all" || t.district === DISTRICT);
  const lastQualifying = rows.reduce((last, team, i) => (team.qualifies ? i : last), -1);
  const cutoffText = DATA.rule.qualifiers ? `Playoff cutoff: top ${DATA.rule.qualifiers}` : "";

  rows.forEach((team, index) => {
    const nameCell = cell("");
    if (team.rank === null) nameCell.append(el("span", "", team.name));
    else nameCell.append(teamLink(team));
    if (team.district_champion) nameCell.append(el("span", "chip", "district champ"));
    if (team.tie) nameCell.append(el("span", "chip", "tied"));
    if (team.provisional && !allProvisional) {
      nameCell.append(el("span", "chip muted-chip", "provisional"));
    }

    const tr = el("tr");
    tr.append(
      cell(team.rank === null ? "—" : String(team.rank), "num"),
      nameCell,
      cell(team.district || "—", "hide-sm"),
      cell(shortRecord(team), "num"),
      cell(String(team.games_counted), "num hide-sm")
    );
    if (!isRpi()) {
      tr.append(
        cell(team.total_points === null ? "—" : String(team.total_points), "num hide-sm")
      );
    }
    tr.append(
      cell(team.rating === null ? "—" : team.rating.toFixed(decimals()), "num strong"),
      cell(team.qualifies ? "in" : "", "cut hide-sm")
    );
    if (team.rank !== null) {
      tr.className = "row-link";
      tr.addEventListener("click", (event) => {
        if (event.target.closest("a")) return;
        location.hash = `${sliceHash()}/team/${team.id}`;
      });
    }
    tbody.append(tr);
    // The line sits after the last qualifying team so phones see the cut too.
    if (cutoffText && index === lastQualifying && index < rows.length - 1) {
      const divider = el("tr", "cutoff-row");
      const td = cell(cutoffText);
      td.colSpan = columns.length;
      divider.append(td);
      tbody.append(divider);
    }
  });

  table.append(thead, tbody);
  const scroll = el("div", "scroll");
  scroll.append(table);
  wrap.append(scroll);

  if (DATA.rule.seed_by === "district_champion") {
    wrap.append(
      el(
        "p",
        "muted note",
        "District champions take the top seeds, ordered by rating; everyone else follows by rating."
      )
    );
  }

  return wrap;
}

/* --------------------------------------------------------------- team page */

function teamView(id) {
  const wrap = el("section");
  const back = el("a", "back", `← Region ${DATA.region} ${title(DATA.sport)} standings`);
  back.href = sliceHash();

  const team = teamById(id);
  if (!team) {
    document.title = "Team not found · VHSL Power Point Rankings";
    wrap.append(back, el("h1", "", "Team not found"));
    return wrap;
  }
  document.title = `${team.mascot ? team.name + " " + team.mascot : team.name} · Region ${DATA.region} ${title(DATA.sport)} · VHSL Power Point Rankings`;
  wrap.append(back);

  const head = el("div", "team-head");
  head.append(el("h1", "", team.mascot ? `${team.name} ${team.mascot}` : team.name));
  head.append(
    el(
      "p",
      "muted",
      [team.district && team.district + " District", `Class ${team.class}`].filter(Boolean).join(" · ")
    )
  );

  const kpis = el("div", isRpi() ? "kpis kpis-3" : "kpis");
  const addKpi = (label, value, sub) => {
    const box = el("div", "kpi");
    box.append(el("span", "kpi-label", label));
    box.append(el("span", "kpi-value", value));
    if (sub) box.append(el("span", "kpi-sub", sub));
    kpis.append(box);
  };
  addKpi(
    "Rating",
    team.rating === null ? "—" : team.rating.toFixed(decimals()),
    team.provisional
      ? "Minimum rating: some opponent records are missing."
      : isRpi()
        ? "0.4 WP + 0.4 OWP + 0.2 OOWP"
        : "points per game"
  );
  addKpi(
    "Rank",
    team.rank === null ? "—" : "#" + team.rank,
    team.qualifies ? "inside the cut" : `of ${DATA.rated_teams}`
  );
  addKpi("Record", shortRecord(team), `${team.games_counted} games counted`);
  if (isRpi()) {
    const c = team.components || {};
    addKpi("Win rate", (c.wp ?? 0).toFixed(3), "your record");
    addKpi("Opp win rate", (c.owp ?? 0).toFixed(3), "who you played");
    addKpi("Opps' opp win rate", (c.oowp ?? 0).toFixed(3), "their schedule");
  } else {
    addKpi("Points", String(team.total_points), "season total");
  }
  head.append(kpis);
  wrap.append(head);

  if (team.games_counted === 0) {
    wrap.append(el("p", "muted", "No counted games yet."));
    return wrap;
  }

  const equation = el("p", "equation");
  if (isRpi()) {
    const c = team.components || {};
    const w = (DATA.rule && DATA.rule.weights) || { wp: 0.4, owp: 0.4, oowp: 0.2 };
    equation.textContent =
      `${w.wp.toFixed(2)} × ${(c.wp ?? 0).toFixed(3)} + ${w.owp.toFixed(2)} × ${(c.owp ?? 0).toFixed(3)} + ` +
      `${w.oowp.toFixed(2)} × ${(c.oowp ?? 0).toFixed(3)} = ${team.rating.toFixed(4)}`;
  } else {
    equation.textContent = `${team.total_points} points ÷ ${team.games_counted} games = ${team.rating.toFixed(2)}`;
  }
  wrap.append(equation);

  const table = el("table", "games");
  const thead = el("thead");
  const hr = el("tr");
  const columns = isRpi()
    ? [
        ["Wk", "num"],
        ["Date", "hide-sm"],
        ["", ""],
        ["Opponent", ""],
        ["Type", "hide-sm"],
        ["Result", "num"],
        ["Opp win%", "num"],
      ]
    : [
        ["Wk", "num"],
        ["Date", "hide-sm"],
        ["", ""],
        ["Opponent", ""],
        ["Type", "hide-sm"],
        ["Result", "num"],
        ["Opp rec", "num hide-sm"],
        ["Base", "num hide-sm"],
        ["Rider", "num hide-sm"],
        ["Pts", "num"],
      ];
  columns.forEach(([label, cls]) => {
    const th = el("th", cls, label);
    th.scope = "col";
    hr.append(th);
  });
  thead.append(hr);

  const tbody = el("tbody");
  team.breakdown.forEach((row) => {
    const tr = el("tr", row.result === "win" ? "won" : row.result === "loss" ? "lost" : "tied");
    const opponentCell = cell("");
    const opponent = teamById(row.opponent_id);
    opponentCell.append(opponent ? teamLink(opponent, row.opponent) : el("span", "", row.opponent));
    if (row.opponent_class) opponentCell.append(el("span", "chip muted-chip", "C" + row.opponent_class));
    if (row.opponent_unresolved) opponentCell.append(el("span", "chip muted-chip", "partial record"));
    tr.append(
      cell(String(row.week), "num"),
      cell(dateText(row.date).weekday, "hide-sm"),
      cell(row.is_home ? "vs" : "at", "ha"),
      opponentCell,
      cell(row.is_district ? "district" : "non-league", "hide-sm"),
      cell(row.result === "win" ? "W" : row.result === "loss" ? "L" : "T", "num result")
    );
    if (isRpi()) {
      const opponent = teamById(row.opponent_id);
      const pct = opponent && opponent.components ? opponent.components.wp : null;
      tr.append(cell(pct === null ? "—" : pct.toFixed(3), "num"));
    } else {
      tr.append(
        cell(String(row.opponent_wins), "num hide-sm"),
        cell(String(row.base_points), "num hide-sm"),
        cell(String(row.rider_points), "num hide-sm"),
        cell(String(row.points), "num strong")
      );
    }
    tbody.append(tr);
  });

  if (!isRpi()) {
    const tfoot = el("tfoot");
    const foot = el("tr");
    const totalLabel = cell("Season total");
    totalLabel.colSpan = 9;
    foot.append(totalLabel, cell(String(team.total_points), "num strong"));
    tfoot.append(foot);
    table.append(thead, tbody, tfoot);
  } else {
    table.append(thead, tbody);
  }
  const scroll = el("div", "scroll");
  scroll.append(table);
  wrap.append(scroll);

  wrap.append(
    el(
      "p",
      "muted note",
      isRpi()
        ? "RPI is 40% your win rate, 40% the win rate of the teams you played, 20% the win rate of the teams they played. No points, no class."
        : "Base is 26 for a win and 14 for a loss. Rider is 2 points per game won by an opponent you beat, 1 per game won by an opponent you lost to. Rating is total ÷ games counted."
    )
  );
  return wrap;
}

/* ------------------------------------------------------------- slice picker */

function fillSelect(select, values, current, label = (value) => value) {
  select.replaceChildren();
  values.forEach((value) => {
    const option = el("option", "", label(value));
    option.value = value;
    select.append(option);
  });
  select.value = current;
}

/* Takes the route rather than CURRENT so a link to a slice with no data still shows what was
   asked for, and a hidden region select keeps no stale options from the previous slice. */
function renderPicker(sport, season, region) {
  const sportSelect = byId("sport");
  const seasonSelect = byId("season");
  const regionSelect = byId("region");
  const sports = [...new Set(SLICES.map((slice) => slice.sport))].sort();
  fillSelect(sportSelect, sports, sport, title);
  sportSelect.onchange = () => goTo(sportSelect.value, seasonSelect.value);

  // One entry per season, not one per slice: a season has a row per region.
  const seasons = [
    ...new Set(SLICES.filter((slice) => slice.sport === sport).map((slice) => slice.season)),
  ]
    .sort()
    .reverse();
  fillSelect(seasonSelect, seasons, season);
  seasonSelect.onchange = () => goTo(sportSelect.value, seasonSelect.value);

  // Region only matters once the same sport and season exist in more than one region.
  const regions = SLICES.filter((slice) => slice.sport === sport && slice.season === season)
    .map((slice) => slice.region)
    .sort();
  regionSelect.hidden = regions.length < 2;
  regionSelect.replaceChildren();
  if (!regionSelect.hidden) {
    fillSelect(regionSelect, regions, region);
    regionSelect.onchange = () =>
      goTo(sportSelect.value, seasonSelect.value, regionSelect.value);
  }
}

/* Pick the slice for a sport/season pair; a season with no results still has to open. */
function goTo(sport, season, region) {
  const candidates = SLICES.filter(
    (slice) => slice.sport === sport && (!region || slice.region === region)
  );
  const match =
    candidates.find((slice) => slice.season === season && slice.rated_teams) ||
    candidates.find((slice) => slice.season === season) ||
    candidates.find((slice) => slice.rated_teams) ||
    candidates[0];
  if (match) location.hash = `#/${match.season}/${match.sport}/${match.region}`;
}

/* A link to a region nothing is published for: say so and offer the regions that do exist. */
function unknownSliceView(route) {
  const wrap = el("section");
  wrap.append(el("h1", "", `${title(route.sport)} · Region ${route.region} · ${route.season}`));
  const box = el("div", "notice");
  box.append(
    el("strong", "", `No ${route.region} ${title(route.sport).toLowerCase()} results for ${route.season}`)
  );
  const same = SLICES.filter((s) => s.sport === route.sport && s.season === route.season);
  const other = SLICES.filter((s) => s.sport === route.sport && s.season !== route.season);
  const choices = same.length ? same : other.slice(0, 5);
  if (choices.length) {
    box.append(
      el(
        "p",
        "",
        same.length
          ? "Results are only published for these regions:"
          : "Nothing is published for that season yet. Other seasons:"
      )
    );
    const list = el("ul", "slice-links");
    choices.forEach((s) => {
      const li = el("li");
      const link = el("a", "", same.length ? `Region ${s.region}` : `${title(s.sport)} · Region ${s.region} · ${s.season}`);
      link.href = `#/${s.season}/${s.sport}/${s.region}`;
      li.append(link);
      list.append(li);
    });
    box.append(list);
  } else {
    box.append(el("p", "", "Nothing is published for that sport yet."));
  }
  wrap.append(box);
  return wrap;
}

/* The empty state is the whole point when a region has no data: say what is missing and why,
   not what command to run. */
function emptyView() {
  const wrap = el("section");
  document.title = `${title(CURRENT.sport)} · Region ${CURRENT.region} · ${CURRENT.season} · VHSL Power Point Rankings`;
  wrap.append(el("h1", "", `${title(CURRENT.sport)} · Region ${CURRENT.region} · ${CURRENT.season}`));

  const coverage = DATA && DATA.rule ? DATA.rule.coverage : null;
  const box = el("div", "notice");

  if (coverage) {
    box.append(el("strong", "", "No public results for this region"));
    const seen = coverage.games_seen
      ? `${coverage.games_seen} games`
      : "no games";
    const teams = coverage.member_teams === 1 ? "1 team" : `${coverage.member_teams} teams`;
    box.append(
      el("p", "", `We found ${seen} for ${teams} — not enough of a season to rank anyone.`)
    );
    box.append(
      el("p", "muted", `A table appears once most teams have played ${coverage.need} games.`)
    );
  } else {
    box.append(el("strong", "", `No ${title(CURRENT.sport)} results for ${CURRENT.season}`));
    box.append(
      el(
        "p",
        "",
        "None of the sources we are able to read publish results for this sport and season yet, so there is nothing to rank."
      )
    );
  }

  box.append(
    el("p", "muted", "Sources: ArbiterLive and NOVA Sports Live.")
  );
  wrap.append(box);
  return wrap;
}

/* ------------------------------------------------------------------ router */

function parseRoute() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (parts.length < 3) return null;
  return {
    season: parts[0],
    sport: parts[1],
    region: parts[2],
    team: parts[3] === "team" ? parts[4] : null,
  };
}

async function renderRoute() {
  if (!SLICES.length) return;

  let route = parseRoute();
  const view = byId("view");
  view.replaceChildren();

  if (!route) {
    const best = SLICES.find((s) => s.rated_teams > 0) || SLICES[0];
    renderPicker(best.sport, best.season, best.region);
    byId("subtitle").textContent = "Virginia high school sports";
    view.append(landingView());
    window.scrollTo(0, 0);
    return;
  }

  const slice = SLICES.find(
    (s) => s.season === route.season && s.sport === route.sport && s.region === route.region
  );

  renderPicker(route.sport, route.season, route.region);
  byId("subtitle").textContent = `${title(route.sport)} · Region ${route.region} · ${route.season} season`;

  if (!slice) {
    document.title = `${title(route.sport)} · Region ${route.region} · ${route.season} · VHSL Power Point Rankings`;
    view.append(unknownSliceView(route));
    return;
  }

  CURRENT = slice;

  if (!slice.file && !CLOUD) {
    DATA = null;
    view.append(emptyView());
    return;
  }

  if (
    !DATA ||
    DATA.season !== route.season ||
    DATA.sport !== route.sport ||
    DATA.region !== route.region
  ) {
    try {
      DATA = await fetchSlice(slice);
    } catch (error) {
      DATA = null;
      view.append(el("p", "", `Could not load ${title(slice.sport)} ${slice.season} (${error.message}).`));
      return;
    }
  }

  // The district filter is view state, not route state. Reset it only when the slice changes,
  // or every click on a chip would be undone by the re-render it triggers.
  const slice_key = `${route.season}/${route.sport}/${route.region}`;
  if (slice_key !== DISTRICT_SLICE) {
    DISTRICT_SLICE = slice_key;
    DISTRICT = "all";
  }

  if (!DATA.rated_teams) {
    view.append(emptyView());
    return;
  }

  view.append(route.team ? teamView(route.team) : standingsView());
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", renderRoute);

async function boot() {
  const index = await fetchIndex();
  SLICES = index.slices;
  await renderRoute();
}

boot().catch((error) => {
  byId("empty").hidden = false;
  byId("empty").append(
    el("p", "", `Could not load the data index (${error.message}). Run make all, then reload.`)
  );
});
