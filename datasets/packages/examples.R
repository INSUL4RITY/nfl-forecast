# One short example for each nflverse R package. From the datasets/packages folder:
#   & "C:\Program Files\R\R-4.5.2\bin\Rscript.exe" examples.R
.libPaths(c(normalizePath("r-library"), .libPaths()))
suppressPackageStartupMessages({ library(nflreadr); library(ggplot2) })
season <- most_recent_season()

cat("\nnflreadr: the latest transactions\n")
moves <- load_transactions(season)
print(head(as.data.frame(moves[order(moves$date, decreasing = TRUE), c("date", "full_name", "description", "from_team", "to_team")]), 5))

cat("\nnflseedR: who has clinched or been eliminated\n")
games <- load_schedules(season)
print(as.data.frame(nflseedR::nfl_clinching_status(games)))

cat("\nnfl4th: the closest 4th-down calls of the last week played\n")
pbp <- load_pbp(season)
last <- max(pbp$week)
fourth <- nfl4th::add_4th_probs(pbp[pbp$week == last & pbp$down %in% 4, ])
fourth <- fourth[!is.na(fourth$go_boost), ]
print(head(as.data.frame(fourth[order(abs(fourth$go_boost)), c("game_id", "posteam", "ydstogo", "yardline_100", "go_boost", "play_type")]), 5))

cat("\nnflfastR: team stats worked out from the plays\n")
stats <- nflfastR::calculate_stats(season, summary_level = "season", stat_type = "team", season_type = "REG")
print(head(as.data.frame(stats[order(stats$passing_epa, decreasing = TRUE), c("team", "games", "passing_epa", "rushing_epa")]), 5))

cat("\nnflplotR: a chart with team logos\n")
p <- ggplot(stats, aes(rushing_epa, passing_epa)) + nflplotR::geom_nfl_logos(aes(team_abbr = team), width = 0.06) +
  labs(title = paste("Offence by EPA,", season), x = "Rushing EPA", y = "Passing EPA", caption = "Data: nflverse") + theme_minimal()
dir.create("../exports", showWarnings = FALSE)
ggsave("../exports/offence_epa.png", p, width = 8, height = 6, dpi = 120, bg = "white")
cat("saved ../exports/offence_epa.png\n")
