-- Basketball games can't end in a tie. A tie means a bad row in the source.
select * from {{ ref('fct_games') }} where home_score = away_score
