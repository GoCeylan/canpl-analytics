# CPL Closing Odds

This dataset is intentionally empty.

Bookmaker odds (closing lines and pre-match quotes) are third-party data owned by
the bookmakers and odds aggregators that publish them. They are not redistributed
here, and the CC-BY-4.0 license of this repository does not cover them.

The CSV files keep their headers so the `/api/odds` and `/api/odds-quotes`
endpoints respond with an empty list instead of an error.

## File format (for reference)

`cpl_YYYY_closing_odds.csv`:
`match_id,date,home_team,away_team,bookmaker,closing_home,closing_draw,closing_away,closing_over_2.5,closing_under_2.5[,closing_ah0_home,closing_ah0_away],scraped_at`

All odds are decimal. Implied probability = 1 / odds; the sum across outcomes
exceeds 1 by the bookmaker margin.
