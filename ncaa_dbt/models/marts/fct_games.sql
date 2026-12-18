-- One row per game. The source lists each game twice (once per team), so we
-- build an order-independent key and keep one copy, oriented home vs. away.
with games as (
    select
        *,
        md5(season || '|' || game_date || '|' || least(team, opponent) || '|' || greatest(team, opponent)) as game_key,
        case
            when location = 'H' then team
            when location = 'V' then opponent
            else least(team, opponent)          -- neutral site: alphabetical order
        end as home_team
    from {{ ref('stg_game_results') }}
),

deduped as (
    select *
    from games
    qualify row_number() over (partition by game_key order by team) = 1
)

select
    game_key,
    season,
    game_date,
    home_team,
    case when home_team = team then opponent else team end          as away_team,
    case when home_team = team then team_score else opp_score end   as home_score,
    case when home_team = team then opp_score else team_score end   as away_score,
    location = 'N'                                                   as neutral_site,
    went_to_ot,
    both_d1
from deduped
