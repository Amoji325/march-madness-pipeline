-- How big is home-court advantage, and does it change?
-- Only Division I vs. Division I games at one team's home arena.
select
    season,
    count(*)                                                                as home_games,
    round(100.0 * avg(case when home_score > away_score then 1 else 0 end), 1) as home_win_pct,
    round(avg(home_score - away_score), 1)                                   as avg_home_margin
from {{ ref('fct_games') }}
where not neutral_site
  and both_d1
group by season
order by season
