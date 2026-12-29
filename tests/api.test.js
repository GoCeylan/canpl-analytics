const assert = require('node:assert/strict');
const test = require('node:test');

function stats(values) {
  return Object.entries(values).map(([statsId, statsValue]) => ({ statsId, statsValue }));
}

const fakePlayers = [
  ['p1', 'Ari', 'Striker', 'Forward', 'Forge', { 'games-played': 10, 'minutes-played': 800, goals: 8, assists: 2, 'goal-involvements': 10, 'total-scoring-attempts': 30, 'on-target-scoring-attempts': 17, 'total-attacking-assist': 12, 'accurate-pass-percentage': 81, 'total-pass': 260, 'accurate-pass': 210, tackle: 8, interception: 2, Recoveries: 20, Duels: 40, 'Duels won': 23 }],
  ['p2', 'Bea', 'Maker', 'Midfielder', 'Cavalry', { 'games-played': 11, 'minutes-played': 850, goals: 3, assists: 7, 'goal-involvements': 10, 'total-scoring-attempts': 18, 'on-target-scoring-attempts': 8, 'total-attacking-assist': 30, 'accurate-pass-percentage': 89, 'total-pass': 540, 'accurate-pass': 480, tackle: 30, interception: 20, Recoveries: 60, Duels: 70, 'Duels won': 45 }],
  ['p3', 'Cam', 'Back', 'Defender', 'Pacific', { 'games-played': 12, 'minutes-played': 940, goals: 1, assists: 1, 'goal-involvements': 2, 'accurate-pass-percentage': 91, 'total-pass': 650, 'accurate-pass': 590, tackle: 40, interception: 35, Recoveries: 75, Duels: 90, 'Duels won': 62, 'Total Clearances': 50 }],
  ['p4', 'Dee', 'Keeper', 'Goalkeeper', 'Vancouver FC', { 'games-played': 12, 'minutes-played': 1080, saves: 55, 'goals-conceded': 12, 'accurate-pass-percentage': 76, 'total-pass': 300, 'accurate-pass': 228 }],
].map(([id, first, last, roleLabel, team, values]) => ({
  playerId: `cpl::Football_Player::${id}`,
  mediaFirstName: first,
  mediaLastName: last,
  roleLabel,
  team: { teamId: `team-${team}`, officialName: team },
  stats: stats(values),
}));

const fakeMatches = [{
  matchId: 'match-live-1', seasonId: 'season-2026', matchDateUtc: '2026-08-25T23:00:00Z',
  matchDateLocal: '2026-08-25T19:00:00', localTimeUtcOffset: '-04:00', status: 'UPCOMING', phase: 'PRE_MATCH',
  home: { teamId: 'forge', officialName: 'Forge' }, away: { teamId: 'cavalry', officialName: 'Cavalry' },
  stadiumName: 'Hamilton Stadium', cityName: 'Hamilton', editorial: { broadcasters: {} },
}];

const fakeStandings = [{
  teamId: 'forge', officialName: 'Forge', acronymName: 'FOR', qualification: { qualificationLabel: 'Final Series' },
  stats: stats({ rank: 1, points: 40, 'matches-played': 18, win: 12, draw: 4, lose: 2, 'goals-for': 30, 'goals-against': 12, 'goal-difference': 18, movement: 'stable' }),
}];

const fakeTeams = [{
  teamId: 'forge', officialName: 'Forge', acronymName: 'FOR',
  stats: stats({ 'games-played': 18, 'total-points': 40, 'total-wins': 12, 'total-draws': 4, 'total-losses': 2, goals: 30, 'goals-against': 12, 'total-scoring-attempts': 200, 'passes-accuracy': 86 }),
}];

global.fetch = async (url) => {
  let body;
  if (url.includes('/stats/players')) body = { players: fakePlayers, pagination: { totalPages: 1 } };
  else if (url.includes('/stats/teams')) body = { teams: fakeTeams, pagination: { totalPages: 1 } };
  else if (url.includes('/standings')) body = { teams: fakeStandings };
  else if (url.includes('/matches')) body = { matches: fakeMatches };
  else body = {};
  return { ok: true, status: 200, json: async () => body };
};

function response() {
  return {
    statusCode: 200,
    headers: {},
    headersSent: false,
    setHeader(name, value) { this.headers[name] = value; },
    status(code) { this.statusCode = code; return this; },
    json(body) { this.body = body; this.headersSent = true; return this; },
    end() { this.headersSent = true; return this; },
  };
}

async function call(path, query = {}) {
  const handler = require(`../api/${path}/route.js`);
  const req = { method: 'GET', query, headers: {}, socket: { remoteAddress: 'test' } };
  const res = response();
  await handler(req, res);
  return res;
}

test('discovery exposes the complete v1 surface', async () => {
  const res = await call('index');
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.version, '2.0.0');
  assert.ok(res.body.endpoints['/api/v1/players']);
  assert.ok(res.body.endpoints['/api/v1/leagues']);
});

test('single serverless router dispatches v1 resources', async () => {
  const router = require('../api/router.js');
  const req = { method: 'GET', url: '/api/router.js?resource=seasons', query: { resource: 'seasons' }, headers: {}, socket: { remoteAddress: 'router-test' } };
  const res = response();
  await router(req, res);
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.count, 8);
});

test('historical match archive and pagination work', async () => {
  const res = await call('matches', { season: '2019', limit: '2' });
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.total, 100);
  assert.equal(res.body.matches.length, 2);
  assert.equal(res.body.has_more, true);
});

test('current standings use the official feed model', async () => {
  const res = await call('standings', { season: '2026' });
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.source, 'official-cpl-live');
  assert.equal(res.body.standings[0].team, 'Forge FC');
  assert.equal(res.body.standings[0].points, 40);
});

test('player endpoint rates, filters, and sorts players', async () => {
  const res = await call('players', { eligible: 'true', sort: 'rating', limit: '3' });
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.count, 3);
  assert.ok(res.body.players.every((player) => player.rating_eligible));
  assert.ok(res.body.players[0].rating >= res.body.players[1].rating);
  assert.equal(typeof res.body.players[0].rating_breakdown.attack, 'number');
});

test('leaderboards provide multiple requested boards', async () => {
  const res = await call('leaderboards', { metric: 'rating,goals,assists', limit: '3' });
  assert.equal(res.statusCode, 200);
  assert.deepEqual(res.body.leaderboards.map((board) => board.metric), ['rating', 'goals', 'assists']);
});

test('context datasets are queryable', async () => {
  const [venues, weather, referees] = await Promise.all([
    call('venues', { active_only: 'true' }),
    call('weather', { team: 'Forge', limit: '1' }),
    call('referees', { season: '2025', summary: 'true' }),
  ]);
  assert.ok(venues.body.count >= 1);
  assert.equal(weather.body.count, 1);
  assert.ok(referees.body.count >= 1);
});

test('bulk match stats preserve ISO dates and advanced fields', async () => {
  const res = await call('match-stats', { season: '2025' });
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.count, 117);
  assert.match(res.body.matches[0].date, /^2025-\d{2}-\d{2}$/);
  assert.ok(res.body.matches.some((match) => match.has_data));
});

test('bad query values return a stable error', async () => {
  const res = await call('players', { order: 'sideways' });
  assert.equal(res.statusCode, 400);
  assert.equal(res.body.status, 400);
  assert.match(res.body.message, /asc or desc/);
});

test('leagues: catalogue, filters, datasets and errors', async () => {
  const all = await call('leagues');
  assert.equal(all.statusCode, 200);
  assert.ok(all.body.count >= 20);
  const nsl = all.body.leagues.find((l) => l.id === 'nsl');
  assert.equal(nsl.tier, 1);
  assert.equal(nsl.gender, 'women');

  const on = await call('leagues', { province: 'on' });
  assert.ok(on.body.leagues.every((l) => l.province === 'ON'));

  const st = await call('leagues', { league: 'opl-mens-ontario-premier-league-1', season: '2026', dataset: 'standings' });
  assert.equal(st.statusCode, 200);
  assert.ok(st.body.data.standings.length >= 10);
  assert.ok(st.body.data.standings.every((r) => typeof r.points === 'number'));

  assert.equal((await call('leagues', { league: 'nope' })).statusCode, 404);
  assert.equal((await call('leagues', { league: 'nsl', season: '1999' })).statusCode, 404);
});

test('core endpoints accept league= for other Canadian leagues', async () => {
  const st = await call('standings', { league: 'nsl' });
  assert.equal(st.statusCode, 200);
  assert.equal(st.body.league.id, 'nsl');
  assert.ok(st.body.standings.every((r) => typeof r.points === 'number' && r.team));

  const m = await call('matches', { league: 'usports-oua-men', season: '2026-27', status: 'FINISHED', limit: '5' });
  assert.equal(m.statusCode, 200);
  assert.ok(m.body.total > 50);
  assert.ok(m.body.matches.every((x) => Number.isInteger(x.home_goals) && x.home_team && x.away_team));

  const p = await call('players', { league: 'usports-oua-men', sort: 'goals', limit: '1' });
  assert.equal(p.statusCode, 200);
  assert.ok(p.body.players[0].stats.goals >= 1);

  const lb = await call('leaderboards', { league: 'nsl', metric: 'goals' });
  assert.equal(lb.statusCode, 200);
  assert.equal(lb.body.leaderboards[0].rows[0].rank, 1);

  const t = await call('teams', { league: 'bcpl-mens-british-columbia-premier-league' });
  assert.equal(t.statusCode, 200);
  assert.ok(t.body.count >= 6);

  // Below the pro tier, no player data is published: a clear 404, not an empty list.
  assert.equal((await call('players', { league: 'opl-mens-ontario-premier-league-1' })).statusCode, 404);
  assert.equal((await call('matches', { league: 'nope' })).statusCode, 404);

  // league omitted = CPL, unchanged.
  const cpl = await call('standings', { season: '2025' });
  assert.equal(cpl.statusCode, 200);
  assert.equal(cpl.body.league, undefined);
});

test('matches: several leagues at once and match_id lookup', async () => {
  const both = await call('matches', { league: 'nsl,usports-oua-men', from: '2026-01-01', limit: '500' });
  assert.equal(both.statusCode, 200);
  const ids = new Set(both.body.matches.map((m) => m.league_id));
  assert.ok(ids.has('nsl') && ids.has('usports-oua-men'));
  assert.equal(both.body.leagues.length, 2);
  const one = both.body.matches[0];
  const found = await call('matches', { league: one.league_id, match_id: one.match_id });
  assert.equal(found.body.matches.length, 1);
  assert.equal(found.body.matches[0].match_id, one.match_id);
  assert.equal((await call('matches', { league: 'nsl,cpl' })).statusCode, 400);
  assert.equal((await call('matches', { league: 'nsl,nope' })).statusCode, 404);
});
