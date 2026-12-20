// Multi-league support for the core endpoints. `league` defaults to the CPL; any other id
// from /api/v1/leagues is served from data/leagues/index.json (built by
// scripts/leagues/build_index.py) in the same shapes the CPL endpoints use.
const INDEX = require('../../data/leagues/index.json');

const CPL = 'cpl';

function leagueParam(query) {
  const id = String(query.league || CPL).toLowerCase();
  if (id === CPL) return { cpl: true, id };
  const league = INDEX.leagues.find((l) => l.id === id);
  return { cpl: false, id, league };
}

function unknownLeague(res, errors, id) {
  return errors.notFound(res, `Unknown league: ${id}. Use league=cpl or an id from /api/v1/leagues`);
}

const seasonKeys = (league) => Object.keys(league.seasons).sort();
const latestSeason = (league) => seasonKeys(league).filter((s) => !/playoff|exhibition/.test(s)).pop() || seasonKeys(league).pop();
const seasonLabel = (key) => key.replace(/_regular_season$/, '');

function pickSeasons(league, season) {
  if (season === undefined || season === null || season === '') return seasonKeys(league);
  const want = String(season);
  return seasonKeys(league).filter((s) => s === want || seasonLabel(s) === want);
}

// U SPORTS publishes abbreviated column names; map them onto the names the NSL and CPL use.
const STAT_NAMES = {
  gp: 'games', gs: 'starts', g: 'goals', a: 'assists', pts: 'points', sh: 'shots', 'sh%': 'shot_pct',
  sog: 'shots_on_target', 'sog%': 'shots_on_target_pct', yc: 'yellow_cards', rc: 'red_cards',
  pk: 'penalties', gw: 'game_winning_goals', ga: 'goals_against', sv: 'saves', 'sv%': 'save_pct',
  min: 'minutes', ties: 'draws', 'g/g': 'goals_per_game', 'a/g': 'assists_per_game', 'pts/g': 'points_per_game',
};
const renameStats = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [STAT_NAMES[k] || k, v]));

const num = (v) => (v === null || v === undefined || v === '' ? null : Number(v));

function matches(league, season) {
  return pickSeasons(league, season).flatMap((key) => (league.seasons[key].matches || []).map((m, i) => {
    const kickoff = m.kickoff_utc || null;
    const date = m.date || (kickoff ? String(kickoff).slice(0, 10) : null);
    const finished = m.home_goals !== null && m.home_goals !== undefined && m.away_goals !== null && m.away_goals !== undefined;
    return {
      match_id: m.match_id ? String(m.match_id) : `${league.id}-${seasonLabel(key)}-${date}-${i}`,
      season: seasonLabel(key),
      date,
      kickoff_utc: kickoff,
      status: finished ? 'FINISHED' : 'UPCOMING',
      home_team: m.home,
      away_team: m.away,
      home_goals: finished ? num(m.home_goals) : null,
      away_goals: finished ? num(m.away_goals) : null,
      stadium: m.venue || null,
      group: m.division || (m.competition && m.competition !== league.name ? m.competition : null),
      kind: m.kind || null,
      competition: league.id,
      source: league.source,
    };
  }));
}

function standings(league, season) {
  const key = pickSeasons(league, season ?? latestSeason(league)).find((s) => league.seasons[s].standings);
  if (!key) return { season: season ?? null, rows: [] };
  const rows = league.seasons[key].standings.map((r) => {
    const gf = num(r.goals_for);
    const ga = num(r.goals_against);
    return {
      position: num(r.position),
      team: r.team || r.club,
      group: r.group || null,
      played: num(r.played),
      wins: num(r.wins),
      draws: num(r.draws),
      losses: num(r.losses),
      goals_for: gf,
      goals_against: ga,
      goal_difference: r.goal_diff !== undefined && r.goal_diff !== null ? num(r.goal_diff) : gf !== null && ga !== null ? gf - ga : null,
      points: num(r.points),
    };
  });
  return { season: seasonLabel(key), rows };
}

function players(league, season) {
  const key = pickSeasons(league, season ?? latestSeason(league)).find((s) => league.seasons[s].player_stats);
  if (!key) return { season: season ?? null, rows: [], available: false };
  const keepers = new Map((league.seasons[key].goalkeeper_stats || []).map((g) => [`${g.player}|${g.team}`, g]));
  const rows = league.seasons[key].player_stats.map((p) => {
    const { season: _s, player, club, team, player_url: _u, club_url: _c, ...stats } = p;
    const gk = keepers.get(`${player}|${team || club}`);
    const goalkeeping = gk ? renameStats((({ season: _x, player: _p, team: _t, ...g }) => g)(gk)) : undefined;
    return { name: player, team: team || club, season: seasonLabel(key), stats: renameStats(stats), goalkeeping };
  });
  return { season: seasonLabel(key), rows, available: true };
}

function teams(league) {
  const names = new Map();
  for (const key of seasonKeys(league)) {
    const sets = league.seasons[key];
    (sets.standings || []).forEach((r) => names.set(r.team || r.club, seasonLabel(key)));
    (sets.matches || []).forEach((m) => { names.set(m.home, seasonLabel(key)); names.set(m.away, seasonLabel(key)); });
  }
  const latest = seasonLabel(latestSeason(league));
  return [...names.entries()]
    .filter(([name]) => name)
    .map(([name, last]) => ({ name, last_season: last, current_season: last === latest, league: league.id }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

function summary(league) {
  return {
    id: league.id, name: league.name, organization: league.organization, province: league.province,
    gender: league.gender, age_group: league.age_group, tier: league.tier, kind: league.kind, source: league.source,
  };
}

module.exports = { INDEX, CPL, leagueParam, unknownLeague, matches, standings, players, teams, summary, seasonKeys, seasonLabel };
