# Installs the nflverse R packages into the r-library folder next to this file; the PC's own R library is not touched.
# nflreadr comes from the nflverse's own server: that version has load_transactions() and the rebuilt officials data.
args <- commandArgs(trailingOnly = TRUE)
lib <- if (length(args)) args[[1]] else "r-library"
dir.create(lib, showWarnings = FALSE, recursive = TRUE)
.libPaths(c(normalizePath(lib), .libPaths()))
options(timeout = 600)
kind <- if (.Platform$OS.type == "windows") "win.binary" else getOption("pkgType")
wanted <- c("nflreadr", "nflfastR", "nflplotR", "nflseedR", "nfl4th", "nflverse")
install.packages(wanted, lib = lib, repos = "https://cloud.r-project.org", type = kind, quiet = TRUE)
install.packages("nflreadr", lib = lib, repos = c("https://nflverse.r-universe.dev", "https://cloud.r-project.org"), type = kind, quiet = TRUE)
for (p in wanted) cat(sprintf("%-10s %s\n", p, as.character(packageVersion(p, lib.loc = lib))))
