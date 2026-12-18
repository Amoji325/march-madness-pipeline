-- Clean, typed version of the raw feed. Drops games that were canceled,
-- postponed, or not played yet (no score).
with source as (
    select * from {{ source('raw', 'game_results') }}
)

select
    season,
    make_date(year, month, day)            as game_date,
    trim(team)                             as team,
    trim(opponent)                         as opponent,
    location,                               -- H = home, V = away, N = neutral
    teamscore                              as team_score,
    oppscore                               as opp_score,
    coalesce(ot, '') <> ''                 as went_to_ot,
    d1 = 2                                 as both_d1,
    source_file,
    loaded_at
from source
where not coalesce(canceled, false)
  and not coalesce(postponed, false)
  and teamscore is not null
  and oppscore is not null
