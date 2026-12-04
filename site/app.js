"use strict";

/* Two views, hash-routed so a team page can be linked and the back button works:
 *   #/            standings for the region, filterable by district
 *   #/team/<id>   one team's season, game by game, with the arithmetic shown
 */

const byId = (id) => document.getElementById(id);
const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};
const cell = (text, className) => el("td", className, text);

let DATA = null;
let DISTRICT = "all";
let dataSource = "";

const shortRecord = (team) => {
  const { wins, losses, ties } = team.record;
  return ties ? `${wins}–${losses}–${ties}` : `${wins}–${losses}`;
};

const teamById = (id) => (DATA ? DATA.teams.find((t) => t.id === id) : null);

function teamLink(team, name) {
  const link = el("a", "team-link", name || team.name);
  link.href = `#/team/${team.id}`;
  return link;
}

/* ---------------------------------------------------------------- standings */

function standingsView() {
  const districts = ["all", ...[...new Set(DATA.teams.map((t) => t.district).filter(Boolean))].sort()];
  const wrap = el("section");

  const head = el("div", "view-head");
  head.append(el("h1", "", "Region " + DATA.region + " standings"));
  head.append(
    el("p", "muted", `Every team's first ${DATA.rule.counted_games_limit || "—"} games, ranked by power-point rating.`)
  );
  wrap.append(head);

  const nav = el("nav", "chips");
  nav.setAttribute("aria-label", "Filter by district");
  districts.forEach((name) => {
    const button = el("button", "chip-button" + (DISTRICT === name ? " is-on" : ""), name === "all" ? "All districts" : name);
    button.type = "button";
    button.setAttribute("aria-pressed", String(DISTRICT === name));
    button.addEventListener("click", () => {
      DISTRICT = name;
      renderRoute();
    });
    nav.append(button);
  });
  wrap.append(nav);

  const shown = DATA.teams.filter((t) => DISTRICT === "all" || t.district === DISTRICT);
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
  shown.forEach((team) => {
    const tr = el("tr");
    const rank = cell(team.rank === null ? "—" : String(team.rank), "num");
    const nameCell = cell("");
    if (team.rank === null) nameCell.append(el("span", "", team.name));
    else nameCell.append(teamLink(team));
    if (team.tie) nameCell.append(el("span", "chip", "tied"));
    if (team.provisional) nameCell.append(el("span", "chip muted-chip", "provisional"));
    tr.append(
      rank,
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
        `Cut marks the top ${DATA.rule.qualifiers}. That is a projection from the rule file, not a published bracket.`
      )
    );
  }
  return wrap;
}

/* --------------------------------------------------------------- team page */

function teamView(id) {
  const team = teamById(id);
  if (!team) {
    const missing = el("section");
    missing.append(el("h1", "", "Team not found"));
    const back = el("a", "", "Back to standings");
    back.href = "#/";
    missing.append(back);
    return missing;
  }

  const wrap = el("section");

  const back = el("a", "back", "← Region " + DATA.region + " standings");
  back.href = "#/";
  wrap.append(back);

  const head = el("div", "team-head");
  head.append(el("h1", "", team.name));
  const meta = el("p", "muted");
  meta.textContent = [team.district && team.district + " District", `Class ${team.class}`].filter(Boolean).join(" · ");
  head.append(meta);

  const kpis = el("div", "kpis");
  const addKpi = (label, value, sub) => {
    const box = el("div", "kpi");
    box.append(el("span", "kpi-label", label));
    box.append(el("span", "kpi-value", value));
    if (sub) box.append(el("span", "kpi-sub", sub));
    kpis.append(box);
  };
  addKpi("Rating", team.rating === null ? "—" : team.rating.toFixed(2), team.provisional ? "provisional floor" : "points per game");
  addKpi("Rank", team.rank === null ? "—" : "#" + team.rank, team.qualifies ? "inside the cut" : `of ${DATA.rated_teams}`);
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
    if (row.opponent_unresolved) opponentCell.append(el("span", "chip muted-chip", "no results"));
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

  const explain = el("p", "muted note");
  explain.textContent =
    "Base is 26 for a win and 14 for a loss. Rider is 2 points for each game won by an opponent you beat, 1 for each game won by an opponent you lost to. Points are the sum, and the rating is points ÷ games.";
  wrap.append(explain);
  return wrap;
}

/* ------------------------------------------------------------------ router */

function renderRoute() {
  if (!DATA) return;
  const view = byId("view");
  view.replaceChildren();

  const hash = location.hash.replace(/^#\/?/, "");
  if (hash.startsWith("team/")) {
    view.append(teamView(hash.slice(5)));
  } else {
    view.append(standingsView());
  }
  window.scrollTo(0, 0);
}

function render(data) {
  DATA = data;
  const verified = data.rule && data.rule.verified;
  byId("subtitle").textContent =
    (data.sport || "football").charAt(0).toUpperCase() +
    (data.sport || "football").slice(1) +
    " · Region " + (data.region || "") + " · " + (data.season || "") + " season";
  byId("rule-tag").textContent = verified ? "verified rule" : "unverified rule";
  byId("rule-tag").classList.toggle("warn", !verified);
  byId("demo-banner").hidden = !data.demo;
  byId("rule-banner").hidden = Boolean(verified) || !data.rated_teams || Boolean(data.demo);

  const days = data.as_of
    ? Math.floor((Date.now() - new Date(data.as_of + "T12:00:00")) / 86400000)
    : null;
  const when = days === null ? "" : days === 0 ? "today" : days === 1 ? "1 day ago" : days + " days ago";
  byId("freshness").textContent = data.as_of
    ? `Data as of ${data.as_of} (${when}) · ${data.rated_teams} of ${data.member_teams} teams have counted games · ${data.games_counted} games`
    : "No completed games in the dataset.";
  byId("freshness").classList.toggle("stale", days !== null && days > 2);

  const sources = [...new Set(data.teams.flatMap((t) => t.breakdown.map((b) => b.source)).filter(Boolean))];
  if (sources.length) byId("freshness").textContent += ` · sources: ${sources.join(", ")}`;
  if (dataSource) byId("freshness").textContent += ` · read from ${dataSource}`;

  if (!data.rated_teams) {
    byId("empty").hidden = false;
    return;
  }
  renderRoute();
}

window.addEventListener("hashchange", renderRoute);

let DATA_SOURCE_USED = "";
const SOURCES = [window.VHSL_DATA_URL, "data/ratings.json"].filter(Boolean);

async function loadData() {
  for (const url of SOURCES) {
    try {
      const response = await fetch(url, { cache: "no-cache" });
      if (response.ok) {
        const resolved = new URL(url, location.href);
        dataSource = resolved.host + resolved.pathname;
        return response.json();
      }
    } catch (error) {
      /* try the next source */
    }
  }
  throw new Error("no data source reachable");
}

loadData()
  .then(render)
  .catch((error) => {
    byId("empty").hidden = false;
    byId("freshness").textContent = `Could not load ratings (${error.message}).`;
  });
