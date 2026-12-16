"use strict";

/* Routes
 *   #/<season>/<sport>/<region>              standings for one slice
 *   #/<season>/<sport>/<region>/team/<id>    one team's season
 * An empty hash redirects to the slice with the most data, so the picker always has a
 * current value and every view is linkable.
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

const title = (s) => {
  const text = (s || "").replace(/-/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};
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

function teamLink(team, name) {
  const link = el("a", "team-link", name || team.name);
  link.href = `${sliceHash()}/team/${team.id}`;
  return link;
}

/* ---------------------------------------------------------------- standings */

function standingsView() {
  const wrap = el("section");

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

  const table = el("table", "standings");
  const thead = el("thead");
  const hr = el("tr");
  [
    ["#", "num"],
    ["Team", ""],
    ["District", "hide-sm"],
    ["W–L", "num"],
    ["GP", "num hide-sm"],
    ["Pts", "num hide-sm"],
    ["Rating", "num"],
    ["Cut", "hide-sm"],
  ].forEach(([label, cls]) => {
    const th = el("th", cls, label);
    th.scope = "col";
    hr.append(th);
  });
  thead.append(hr);

  const tbody = el("tbody");
  DATA.teams
    .filter((t) => DISTRICT === "all" || t.district === DISTRICT)
    .forEach((team) => {
      const nameCell = cell("");
      if (team.rank === null) nameCell.append(el("span", "", team.name));
      else nameCell.append(teamLink(team));
      if (team.tie) nameCell.append(el("span", "chip", "tied"));
      if (team.provisional) nameCell.append(el("span", "chip muted-chip", "provisional"));

      const tr = el("tr");
      tr.append(
        cell(team.rank === null ? "—" : String(team.rank), "num"),
        nameCell,
        cell(team.district || "—", "hide-sm"),
        cell(shortRecord(team), "num"),
        cell(String(team.games_counted), "num hide-sm"),
        cell(
          team.rating === null || team.total_points === null ? "—" : String(team.total_points),
          "num hide-sm"
        ),
        cell(team.rating === null ? "—" : team.rating.toFixed(decimals()), "num strong"),
        cell(team.qualifies ? "in" : "", "cut hide-sm")
      );
      tbody.append(tr);
    });

  table.append(thead, tbody);
  const scroll = el("div", "scroll");
  scroll.append(table);
  wrap.append(scroll);

  return wrap;
}

/* --------------------------------------------------------------- team page */

function teamView(id) {
  const wrap = el("section");
  const back = el("a", "back", `← Region ${DATA.region} ${title(DATA.sport)} standings`);
  back.href = sliceHash();

  const team = teamById(id);
  if (!team) {
    wrap.append(back, el("h1", "", "Team not found"));
    return wrap;
  }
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

  const kpis = el("div", "kpis");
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
    team.provisional ? "floor, see note" : isRpi() ? "0.4 WP + 0.4 OWP + 0.2 OOWP" : "points per game"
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
      cell(row.date, "hide-sm"),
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

function renderPicker() {
  const sportSelect = byId("sport");
  const seasonSelect = byId("season");
  const sports = [...new Set(SLICES.map((slice) => slice.sport))].sort();
  fillSelect(sportSelect, sports, CURRENT.sport, title);
  sportSelect.onchange = () => goTo(sportSelect.value, CURRENT.season);

  // One entry per season, not one per slice: a season has a row per region.
  const seasons = [
    ...new Set(
      SLICES.filter((slice) => slice.sport === CURRENT.sport).map((slice) => slice.season)
    ),
  ]
    .sort()
    .reverse();
  fillSelect(seasonSelect, seasons, CURRENT.season);
  seasonSelect.onchange = () => goTo(CURRENT.sport, seasonSelect.value);

  // Region only matters once the same sport and season exist in more than one region.
  const regionSelect = byId("region");
  const regions = SLICES.filter(
    (slice) => slice.sport === CURRENT.sport && slice.season === CURRENT.season
  )
    .map((slice) => slice.region)
    .sort();
  regionSelect.hidden = regions.length < 2;
  if (!regionSelect.hidden) {
    fillSelect(regionSelect, regions, CURRENT.region);
    regionSelect.onchange = () => goTo(CURRENT.sport, CURRENT.season, regionSelect.value);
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

/* The empty state is the whole point when a region has no data: say what is missing and why,
   not what command to run. */
function emptyView() {
  const wrap = el("section");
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
  if (!route) {
    const best = SLICES.find((s) => s.rated_teams > 0) || SLICES[0];
    history.replaceState(null, "", `#/${best.season}/${best.sport}/${best.region}`);
    route = parseRoute();
  }

  const slice = SLICES.find(
    (s) => s.season === route.season && s.sport === route.sport && s.region === route.region
  );
  const view = byId("view");
  view.replaceChildren();

  if (!slice) {
    view.append(el("h1", "", "Unknown slice"));
    return;
  }

  CURRENT = slice;
  renderPicker();
  byId("subtitle").textContent = `${title(slice.sport)} · Region ${slice.region} · ${slice.season} season`;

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
