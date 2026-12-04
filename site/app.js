"use strict";

const byId = (id) => document.getElementById(id);
const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};

function record(team) {
  const { wins, losses, ties } = team.record;
  return ties ? `${wins}–${losses}–${ties}` : `${wins}–${losses}`;
}

function cell(text, className) {
  const td = el("td", className, text);
  return td;
}

function renderTeam(team) {
  const header = el("tr", "team");
  header.dataset.id = team.id;

  const toggle = el("button", "toggle");
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", "false");
  toggle.setAttribute("aria-controls", `detail-${team.id}`);
  toggle.innerHTML = '<span aria-hidden="true">▸</span>';
  const rankCell = cell("", "num");
  if (team.rank !== null) rankCell.append(document.createTextNode(String(team.rank)));
  rankCell.append(toggle);

  const nameCell = cell("");
  nameCell.append(el("span", "", team.name));
  if (team.tie) nameCell.append(el("span", "chip", "tied"));
  if (team.provisional) nameCell.append(el("span", "chip muted-chip", "provisional"));
  if (team.rank === null) nameCell.append(el("span", "chip muted-chip", "no games"));

  header.append(
    rankCell,
    nameCell,
    cell(team.district || "—"),
    cell(record(team), "num"),
    cell(String(team.games_counted), "num"),
    cell(team.rating === null ? "—" : String(team.total_points), "num"),
    cell(team.rating === null ? "—" : team.rating.toFixed(2), "num strong"),
    cell(team.qualifies ? "in" : "", "cut")
  );

  const detail = el("tr", "detail");
  detail.id = `detail-${team.id}`;
  detail.hidden = true;
  const holder = el("td");
  holder.colSpan = 8;

  if (team.games_counted === 0) {
    holder.append(el("p", "muted", "No counted games yet."));
  } else {
    const sum = el("p", "equation");
    sum.textContent = `${team.total_points} points ÷ ${team.games_counted} games = ${team.rating.toFixed(2)}`;
    holder.append(sum);

    const table = el("table", "breakdown");
    const head = el("tr");
    ["Wk", "Date", "Opponent", "Class", "Type", "Result", "Pts"].forEach((label, i) => {
      const th = el("th", i >= 4 ? "num" : "", label);
      th.scope = "col";
      head.append(th);
    });
    const thead = el("thead");
    thead.append(head);
    const tbody = el("tbody");
    team.breakdown.forEach((row) => {
      const tr = el("tr");
      tr.append(
        cell(String(row.week), "num"),
        cell(row.date),
        cell(row.opponent + (row.note ? ` (${row.note})` : "")),
        cell(String(row.opponent_class), "num"),
        cell(row.is_district ? "district" : "non-district"),
        cell(row.result === "win" ? "W" : row.result === "loss" ? "L" : "T", "num"),
        cell(String(row.points), "num")
      );
      tbody.append(tr);
    });
    const foot = el("tr", "total");
    const label = cell("Total", "");
    label.colSpan = 6;
    foot.append(label, cell(String(team.total_points), "num"));
    const tfoot = el("tfoot");
    tfoot.append(foot);
    table.append(thead, tbody, tfoot);
    const scroll = el("div", "scroll");
    scroll.append(table);
    holder.append(scroll);
  }

  detail.append(holder);

  const setOpen = (open) => {
    detail.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    toggle.firstChild.textContent = open ? "▾" : "▸";
    header.classList.toggle("open", open);
  };
  toggle.addEventListener("click", () => setOpen(detail.hidden));
  header.addEventListener("click", (event) => {
    if (event.target !== toggle) setOpen(detail.hidden);
  });

  return [header, detail];
}

function render(data) {
  const verified = data.rule && data.rule.verified;
  byId("sub-sport").textContent = (data.sport || "football").replace(/^./, (c) => c.toUpperCase());
  byId("sub-region").textContent = "Region " + (data.region || "");
  byId("sub-season").textContent = (data.season || "") + " season";
  byId("rule-tag").textContent = verified ? "verified rule" : "unverified rule";
  byId("rule-tag").classList.toggle("warn", !verified);
  byId("demo-banner").hidden = !data.demo;
  // Nothing to verify when nothing has been computed yet; the demo banner covers the rest.
  byId("rule-banner").hidden = Boolean(verified) || !data.rated_teams || Boolean(data.demo);

  // as_of is the last result in the dataset, so its age is the honest freshness signal:
  // a run that "succeeded" but found nothing new must not look like a fresh update.
  const days = data.as_of
    ? Math.floor((Date.now() - new Date(data.as_of + "T12:00:00")) / 86400000)
    : null;
  const when =
    days === null ? "" : days === 0 ? "today" : days === 1 ? "1 day ago" : days + " days ago";
  byId("freshness").textContent = data.as_of
    ? "Data as of " + data.as_of + " (" + when + ") · " + data.rated_teams + " of " +
      data.member_teams + " teams have counted games · " + data.games_counted + " games"
    : "No completed games in the dataset.";
  byId("freshness").classList.toggle("stale", days !== null && days > 2);

  const sources = [...new Set((data.teams || []).flatMap((t) => t.breakdown.map((b) => b.source)).filter(Boolean))];
  if (sources.length) byId("freshness").textContent += ` · sources: ${sources.join(", ")}`;
  if (dataSource) byId("freshness").textContent += ` · read from ${dataSource}`;

  if (!data.rated_teams) {
    byId("empty").hidden = false;
    return;
  }

  byId("standings").hidden = false;
  byId("caption").textContent =
    `Region 6B standings by power-point rating, ${data.season} ${data.sport}`;
  if (data.rule && data.rule.qualifiers) {
    byId("cut-note").textContent =
      `"Cut" marks the top ${data.rule.qualifiers} — a projection from the rule file, not a published bracket.`;
  }
  if (data.teams.some((t) => t.provisional)) {
    byId("cut-note").textContent +=
      " Teams marked provisional have at least one opponent whose results are missing from the dataset, so their rider points are a floor.";
  }

  const rows = byId("rows");
  data.teams.forEach((team) => rows.append(...renderTeam(team)));
}

// The published data lives on a branch (see publish.py); the local copy is what makes
// `make serve` work offline, and it is the fallback when the branch is unreachable.
let dataSource = "";
const SOURCES = [window.VHSL_DATA_URL, "data/ratings.json"].filter(Boolean);

async function loadData() {
  for (const url of SOURCES) {
    try {
      const response = await fetch(url, { cache: "no-cache" });
      if (response.ok) {
        dataSource = new URL(url, location.href).host + new URL(url, location.href).pathname;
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