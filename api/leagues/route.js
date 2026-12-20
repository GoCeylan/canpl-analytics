const { withMiddleware } = require('../lib/middleware.js');

// Static require so Vercel bundles it. Built by scripts/leagues/build_index.py.
const INDEX = require('../../data/leagues/index.json');

const summary = (league) => ({
  id: league.id,
  name: league.name,
  organization: league.organization,
  province: league.province,
  gender: league.gender,
  age_group: league.age_group,
  tier: league.tier,
  kind: league.kind,
  source: league.source,
  seasons: Object.fromEntries(
    Object.entries(league.seasons).map(([season, sets]) => [season, Object.keys(sets)]),
  ),
});

async function leaguesHandler(req, res, { track, errors }) {
  const { league: id, season, dataset, province, gender, age_group: ageGroup, tier } = req.query;

  if (!id) {
    let leagues = INDEX.leagues;
    if (province) leagues = leagues.filter((l) => l.province.toLowerCase() === String(province).toLowerCase());
    if (gender) leagues = leagues.filter((l) => l.gender === String(gender).toLowerCase());
    if (ageGroup) leagues = leagues.filter((l) => l.age_group.toLowerCase() === String(ageGroup).toLowerCase());
    if (tier) leagues = leagues.filter((l) => String(l.tier) === String(tier));
    track(200);
    return res.status(200).json({
      generated: INDEX.generated,
      notes: INDEX.notes,
      count: leagues.length,
      leagues: leagues.map(summary),
    });
  }

  const league = INDEX.leagues.find((l) => l.id === id);
  if (!league) return errors.notFound(res, `Unknown league: ${id}. List them at /api/v1/leagues`);
  if (!season) {
    track(200);
    return res.status(200).json(summary(league));
  }
  const sets = league.seasons[String(season)];
  if (!sets) return errors.notFound(res, `No ${season} data for ${id}. Seasons: ${Object.keys(league.seasons).join(', ')}`);
  if (dataset && !sets[dataset]) {
    return errors.notFound(res, `No ${dataset} for ${id} ${season}. Datasets: ${Object.keys(sets).join(', ')}`);
  }
  track(200);
  return res.status(200).json({
    league: summary(league),
    season: String(season),
    data: dataset ? { [dataset]: sets[dataset] } : sets,
  });
}

module.exports = withMiddleware(leaguesHandler, {
  endpoint: '/api/leagues',
  cache: 's-maxage=3600, stale-while-revalidate=86400',
});
