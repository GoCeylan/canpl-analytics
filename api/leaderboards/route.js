const { withMiddleware } = require('../lib/middleware.js');
const L = require('../lib/leagues.js');
const { applySeasonRatings } = require('../lib/ratings.js');
const { CURRENT_SEASON, getOfficialPlayers } = require('../lib/sdp.js');

const BOARDS = {
  rating: { label: 'Season rating', field: 'rating', eligible: true },
  goals: { label: 'Goals', field: 'goals' },
  assists: { label: 'Assists', field: 'assists' },
  goal_involvements: { label: 'Goal involvements', field: 'goal_involvements' },
  xg: { label: 'Expected goals', field: 'xg' },
  shots: { label: 'Shots', field: 'shots' },
  shots_on_target: { label: 'Shots on target', field: 'shots_on_target' },
  key_passes: { label: 'Key passes', field: 'key_passes' },
  successful_dribbles: { label: 'Successful dribbles', field: 'successful_dribbles' },
  tackles: { label: 'Tackles', field: 'tackles' },
  interceptions: { label: 'Interceptions', field: 'interceptions' },
  recoveries: { label: 'Recoveries', field: 'recoveries' },
  clearances: { label: 'Clearances', field: 'clearances' },
  saves: { label: 'Saves', field: 'saves' },
  pass_accuracy: { label: 'Pass accuracy', field: 'pass_accuracy' },
};

function buildBoard(players, name, limit, team, position) {
  const config = BOARDS[name];
  let rows = players;
  if (config.eligible) rows = rows.filter((player) => player.rating_eligible);
  if (team) rows = rows.filter((player) => player.team.toLowerCase().includes(team.toLowerCase()));
  if (position) rows = rows.filter((player) => player.position.toLowerCase().includes(position.toLowerCase()));
  rows = rows
    .filter((player) => Number(player[config.field]) > 0)
    .sort((a, b) => b[config.field] - a[config.field] || b.minutes - a.minutes)
    .slice(0, limit)
    .map((player, index) => ({
      rank: index + 1,
      player_id: player.player_id,
      name: player.name,
      team: player.team,
      position: player.position,
      value: player[config.field],
      minutes: player.minutes,
      appearances: player.appearances,
      rating: player.rating,
    }));
  return { metric: name, label: config.label, field: config.field, rows };
}

function otherLeagueBoards(req, res, { track, errors }, league, limit) {
  const result = L.players(league, req.query.season);
  if (!result.available) return errors.notFound(res, `${league.name} does not publish player statistics; standings and results only.`);
  const metrics = [...new Set(result.rows.flatMap((p) => Object.entries(p.stats).filter(([, v]) => typeof v === 'number').map(([k]) => k)))].sort();
  const requested = String(req.query.metric || ['goals', 'assists', 'points'].filter((m) => metrics.includes(m)).join(',')).split(',').filter(Boolean);
  const invalid = requested.filter((m) => !metrics.includes(m));
  if (invalid.length) return errors.badRequest(res, `unknown metric(s) for ${league.id}: ${invalid.join(', ')}. Available: ${metrics.join(', ')}`);
  const boards = requested.map((metric) => ({
    metric,
    rows: result.rows
      .filter((p) => typeof p.stats[metric] === 'number' && (!req.query.team || p.team.toLowerCase().includes(String(req.query.team).toLowerCase())))
      .sort((a, b) => b.stats[metric] - a.stats[metric])
      .slice(0, limit)
      .map((p, i) => ({ rank: i + 1, name: p.name, team: p.team, value: p.stats[metric], games: p.stats.games ?? null })),
  }));
  track(200);
  return res.status(200).json({ league: L.summary(league), season: result.season, count: boards.length, available_metrics: metrics, leaderboards: boards, source: league.source });
}

async function leaderboardsHandler(req, res, { track, errors, validateNumber }) {
  const limitCheck = validateNumber(req.query.limit || '10', 'limit', 1, 100);
  if (!limitCheck.valid) return errors.badRequest(res, limitCheck.error);
  const lg = L.leagueParam(req.query);
  if (!lg.cpl) return lg.league ? otherLeagueBoards(req, res, { track, errors }, lg.league, limitCheck.value) : L.unknownLeague(res, errors, lg.id);
  const requested = String(req.query.metric || 'rating,goals,assists,goal_involvements').split(',').filter(Boolean);
  const invalid = requested.filter((name) => !BOARDS[name]);
  if (invalid.length) return errors.badRequest(res, `unknown metric(s): ${invalid.join(', ')}. Available: ${Object.keys(BOARDS).join(', ')}`);
  const players = applySeasonRatings(await getOfficialPlayers(CURRENT_SEASON));
  const boards = requested.map((name) => buildBoard(players, name, limitCheck.value, req.query.team, req.query.position));
  res.setHeader('Cache-Control', 's-maxage=60, stale-while-revalidate=120');
  track(200);
  return res.status(200).json({
    season: CURRENT_SEASON,
    count: boards.length,
    available_metrics: Object.keys(BOARDS),
    leaderboards: boards,
    source: 'official-cpl-live + CanadaSoccerAPI rating model',
  });
}

module.exports = withMiddleware(leaderboardsHandler, { endpoint: '/api/leaderboards', cache: 's-maxage=60, stale-while-revalidate=120' });
