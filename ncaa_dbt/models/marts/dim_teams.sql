select
    team,
    min(season) as first_season,
    max(season) as last_season,
    count(distinct season) as seasons_tracked
from {{ ref('team_season_summary') }}
group by 1
