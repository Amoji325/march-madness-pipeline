-- Every game is either a win or a loss.
select * from {{ ref('team_season_summary') }} where wins + losses <> games
