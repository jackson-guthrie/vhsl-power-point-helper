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

let SLICES = [];
let DATA = null;      // ratings for the current slice
let CURRENT = null;   // { season, sport, region, file }
let DISTRICT = "all";
let dataSource = "";

const title = (s) => (s || "").charAt(0).toUpperCase() + (s || "").slice(1);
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
  head.append(el("h1", "", `Region ${DATA.region} ${DATA.sport}`));
  head.append(
    el(
      "p",
      "muted",
      `Ranked by power-point rating. Each team's first ${DATA.rule.counted_games_limit || "—"} games count.`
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
        cell(team.rating === null ? "—" : String(team.total_points), "num hide-sm"),
        cell(team.rating === null ? "—" : team.rating.toFixed(2), "num strong"),
        cell(team.qualifies ? "in" : "", "cut hide-sm")
      );
      tbody.append(tr);
    });

  table.append(thead, tbody);
  const scroll = el("div", "scroll");
  scroll.append(table);
  wrap.append(scroll);

  if (DATA.rule.qualifiers) {
    wrap.append(
      el(
        "p",
        "muted note",
        `Cut marks the top ${DATA.rule.qualifiers}, projected from the rule file, not a published bracket.`
      )
    );
  }
  return wrap;
}

/* --------------------------------------------------------------- team page */

function teamView(id) {
  const wrap = el("section");
  const back = el("a", "back", `← Region ${DATA.region} ${DATA.sport} standings`);
  back.href = sliceHash();

  const team = teamById(id);
  if (!team) {
    wrap.append(back, el("h1", "", "Team not found"));
    return wrap;
  }
  wrap.append(back);

  const head = el("div", "team-head");
  head.append(el("h1", "", team.name));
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
    team.rating === null ? "—" : team.rating.toFixed(2),
    team.provisional ? "floor, see note" : "points per game"
  );
  addKpi(
    "Rank",
    team.rank === null ? "—" : "#" + team.rank,
    team.qualifies ? "inside the cut" : `of ${DATA.rated_teams}`
  );
  addKpi("Record", shortRecord(team), `${team.games_counted} games counted`);
  addKpi("Points", String(team.total_points), "season total");
  head.append(kpis);
  wrap.append(head);

  if (team.games_counted === 0) {
    wrap.append(el("p", "muted", "No counted games yet."));
    return wrap;
  }

  const equation = el("p", "equation");
  equation.textContent = `${team.total_points} points ÷ ${team.games_counted} games = ${team.rating.toFixed(2)}`;
  wrap.append(equation);

  const table = el("table", "games");
  const thead = el("thead");
  const hr = el("tr");
  [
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
  ].forEach(([label, cls]) => {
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
      cell(row.result === "win" ? "W" : row.result === "loss" ? "L" : "T", "num result"),
      cell(String(row.opponent_wins), "num hide-sm"),
      cell(String(row.base_points), "num hide-sm"),
      cell(String(row.rider_points), "num hide-sm"),
      cell(String(row.points), "num strong")
    );
    tbody.append(tr);
  });

  const tfoot = el("tfoot");
  const foot = el("tr");
  const totalLabel = cell("Season total");
  totalLabel.colSpan = 9;
  foot.append(totalLabel, cell(String(team.total_points), "num strong"));
  tfoot.append(foot);

  table.append(thead, tbody, tfoot);
  const scroll = el("div", "scroll");
  scroll.append(table);
  wrap.append(scroll);

  wrap.append(
    el(
      "p",
      "muted note",
      "Base is 26 for a win and 14 for a loss. Rider is 2 points per game won by an opponent you beat, 1 per game won by an opponent you lost to. Rating is total ÷ games counted."
    )
  );
  if (team.provisional) {
    wrap.append(
      el(
        "p",
        "muted note",
        "Provisional: at least one opponent's season is only partly in the dataset, so that game's rider points are a floor rather than a total."
      )
    );
  }
  return wrap;
}

/* ------------------------------------------------------------- slice picker */

function renderPicker() {
  const select = byId("slice");
  select.replaceChildren();
  SLICES.forEach((slice) => {
    const option = el(
      "option",
      "",
      `${title(slice.sport)} · ${slice.season}` +
        (slice.rated_teams ? ` · ${slice.rated_teams} teams` : " · no results")
    );
    option.value = `${slice.season}/${slice.sport}/${slice.region}`;
    select.append(option);
  });
  if (CURRENT) select.value = `${CURRENT.season}/${CURRENT.sport}/${CURRENT.region}`;
  select.onchange = () => {
    location.hash = "#/" + select.value;
  };
}

function emptyView() {
  const wrap = el("section");
  wrap.append(el("h1", "", `${title(CURRENT.sport)} ${CURRENT.season}`));
  wrap.append(el("p", "", "No results have been loaded for this slice yet."));
  wrap.append(
    el(
      "p",
      "muted",
      `Add rows to data/inbox/${CURRENT.sport}/games.csv and run make all. The ${CURRENT.region} alignment and the rating rule are already in place.`
    )
  );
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
  byId("rule-tag").textContent = slice.verified ? "verified rule" : "unverified rule";
  byId("rule-tag").classList.toggle("warn", !slice.verified);

  if (!slice.file) {
    DATA = null;
    byId("rule-banner").hidden = true;
    byId("freshness").textContent = "No data for this slice.";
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
      const response = await fetch(slice.file + "?v=" + Date.now());
      if (!response.ok) throw new Error(`${response.status} for ${slice.file}`);
      DATA = await response.json();
    } catch (error) {
      DATA = null;
      byId("freshness").textContent = `Could not load ${slice.file} (${error.message}).`;
      return;
    }
  }

  DISTRICT = "all";
  byId("rule-banner").hidden =
    Boolean(DATA.rule && DATA.rule.verified) || !DATA.rated_teams || Boolean(DATA.demo);

  const days = DATA.as_of
    ? Math.floor((Date.now() - new Date(DATA.as_of + "T12:00:00")) / 86400000)
    : null;
  const when =
    days === null ? "" : days === 0 ? "today" : days === 1 ? "1 day ago" : days + " days ago";
  byId("freshness").textContent = DATA.as_of
    ? `Data as of ${DATA.as_of} (${when}) · ${DATA.rated_teams} of ${DATA.member_teams} teams have counted games · ${DATA.games_counted} games`
    : "No completed games in this dataset.";
  byId("freshness").classList.toggle("stale", days !== null && days > 2);

  const sources = [...new Set(DATA.teams.flatMap((t) => t.breakdown.map((b) => b.source)).filter(Boolean))];
  if (sources.length) byId("freshness").textContent += ` · sources: ${sources.join(", ")}`;
  if (dataSource) byId("freshness").textContent += ` · ${dataSource}`;

  if (!DATA.rated_teams) {
    view.append(emptyView());
    return;
  }

  view.append(route.team ? teamView(route.team) : standingsView());
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", renderRoute);

async function boot() {
  const response = await fetch("data/index.json?v=" + Date.now());
  if (!response.ok) throw new Error(`${response.status} for data/index.json`);
  const index = await response.json();
  SLICES = index.slices;
  dataSource = `${index.slices.length} slices staged`;
  await renderRoute();
}

boot().catch((error) => {
  byId("empty").hidden = false;
  byId("freshness").textContent = `Could not load the data index (${error.message}). Run make all, then reload.`;
});
