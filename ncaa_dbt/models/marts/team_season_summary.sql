-- Season record and scoring profile for every team that the source tracks.
with team_games as (
    select season, home_team as team, home_score as pts_for, away_score as pts_against, neutral_site, went_to_ot
    from {{ ref('fct_games') }}
    union all
    select season, away_team, away_score, home_score, neutral_site, went_to_ot
    from {{ ref('fct_games') }}
),

tracked as (
    select distinct season, team from {{ ref('stg_game_results') }}
)

select
    g.season,
    g.team,
    count(*)                                              as games,
    count(*) filter (where pts_for > pts_against)         as wins,
    count(*) filter (where pts_for < pts_against)         as losses,
    round(avg(case when pts_for > pts_against then 1.0 else 0.0 end), 3) as win_pct,
    round(avg(pts_for), 1)                                as points_per_game,
    round(avg(pts_against), 1)                            as points_allowed_per_game,
    round(avg(pts_for - pts_against), 1)                  as avg_margin,
    count(*) filter (where neutral_site)                  as neutral_site_games,
    count(*) filter (where went_to_ot)                    as overtime_games
from team_games g
join tracked t using (season, team)
group by 1, 2
