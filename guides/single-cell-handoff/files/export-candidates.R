# Build three trusted synthetic R objects from the same source count bundle.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 2L)
root <- args[[1L]]
source(args[[2L]])
suppressPackageStartupMessages(library(Matrix))
suppressPackageStartupMessages(library(SummarizedExperiment))

baseline <- file.path(root, "baseline")
features <- readLines(file.path(baseline, "features.tsv"), encoding = "UTF-8")
observations <- readLines(file.path(baseline, "observations.tsv"), encoding = "UTF-8")
counts <- methods::as(readMM(file.path(baseline, "matrix.mtx")), "CsparseMatrix")
dimnames(counts) <- list(features, observations)
expected <- matrix(c(1, 6, 0, 3, 0, 5, 2, 8, 0, 0, 0, 0, 0, 0, 0), 3L, byrow = TRUE)
stopifnot(identical(unname(as.matrix(counts)), expected),
          identical(features, c("001", "F-001", "F-empty")),
          identical(observations, c("O-B", "O-D", "O-C", "O-A", "O-empty")))

# Construct metadata independently in R using the same fixture specification.
metadata <- data.frame(
  donor_code = c("001", "010", "002", "001", "003"),
  review = c("NA", NA_character_, "", "reviewed", "late"),
  grade = ordered(c("low", "high", "high", NA_character_, "middle"),
                  levels = c("low", "middle", "high", "unused")),
  accepted = c(TRUE, FALSE, NA, TRUE, FALSE),
  row.names = observations
)
feature_order <- c("F-001", "F-empty", "001")
observation_order <- c("O-A", "O-C", "O-empty", "O-B", "O-D")

# The four exact updates preserve every feature total, observation total and sparsity count.
drift_counts <- counts
drift_counts["001", "O-B"] <- 2
drift_counts["001", "O-D"] <- 5
drift_counts["F-001", "O-B"] <- 4
drift_counts["F-001", "O-D"] <- 3
stopifnot(identical(rowSums(counts), rowSums(drift_counts)),
          identical(colSums(counts), colSums(drift_counts)),
          nnzero(counts) == nnzero(drift_counts),
          sum(as.matrix(counts) != as.matrix(drift_counts)) == 4L)

drift_meta <- metadata
drift_meta$donor_code <- as.integer(drift_meta$donor_code)
stopifnot(identical(drift_meta["O-B", "donor_code"], 1L))

export <- function(name, matrix, meta) {
  directory <- file.path(root, name)
  stopifnot(dir.create(directory))
  matrix <- drop0(matrix[feature_order, observation_order])
  meta <- meta[observation_order, , drop = FALSE]
  artifact <- file.path(directory, "object.rds")
  object <- SummarizedExperiment(assays = list(counts = matrix), colData = S4Vectors::DataFrame(meta))
  saveRDS(object, artifact)
  stored <- readRDS(artifact)
  stopifnot(identical(as.data.frame(colData(stored)), meta),
            identical(as.matrix(assay(stored, "counts")), as.matrix(matrix)))

  # Independently read back the observation-by-feature Matrix Market export.
  path <- file.path(directory, "matrix.mtx")
  invisible(writeMM(t(assay(stored, "counts")), path))
  reread <- readMM(path)
  stopifnot(identical(unname(as.matrix(reread)), unname(as.matrix(t(matrix)))))
  writeLines(rownames(stored), file.path(directory, "features.tsv"), useBytes = TRUE)
  writeLines(colnames(stored), file.path(directory, "observations.tsv"), useBytes = TRUE)
  snapshot <- cellmeta_snapshot(stored, native_sha256 = unname(tools::sha256sum(artifact)))
  writeLines(enc2utf8(snapshot), file.path(directory, "metadata.json"), useBytes = TRUE)
}

export("matched", counts, metadata)
export("metadata-drift", counts, drift_meta)
export("counts-drift", drift_counts, metadata)

versions <- lapply(c("Matrix", "SummarizedExperiment", "jsonlite"), function(pkg) as.character(packageVersion(pkg)))
names(versions) <- c("Matrix", "SummarizedExperiment", "jsonlite")
writeLines(jsonlite::toJSON(c(list(R = as.character(getRversion())), versions), auto_unbox = TRUE),
           file.path(root, "r-versions.json"), useBytes = TRUE)
