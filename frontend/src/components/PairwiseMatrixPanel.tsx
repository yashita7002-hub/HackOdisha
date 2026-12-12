import { formatMedicineName, getBadgeStyle } from "../severity";
import type { PairwiseMatrix, PairwiseMatrixEntry } from "../types";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { EvidenceCoverageBadge } from "./EvidenceCoverageBadge";
import { SeverityBadge } from "./SeverityBadge";

interface PairwiseMatrixPanelProps {
  matrix: PairwiseMatrix;
}

function makeKey(a: string, b: string): string {
  const [first, second] = [a.toLowerCase(), b.toLowerCase()].sort();
  return `${first}||${second}`;
}

export function PairwiseMatrixPanel({ matrix }: PairwiseMatrixPanelProps) {
  if (matrix.medicines.length < 2 || matrix.pairs.length === 0) {
    return (
      <div className="rounded-[14px] border border-hairline bg-surface p-5 text-[14px] text-muted">
        Add at least two recognised medicines to view the pairwise interaction
        matrix.
      </div>
    );
  }

  // Deduplicate defensively by canonical key (backend already returns unique n*(n-1)/2 pairs)
  const entryByKey = new Map<string, PairwiseMatrixEntry>();
  const uniquePairs: PairwiseMatrixEntry[] = [];
  for (const entry of matrix.pairs) {
    const key = makeKey(entry.pair[0], entry.pair[1]);
    if (!entryByKey.has(key)) {
      entryByKey.set(key, entry);
      uniquePairs.push(entry);
    }
  }

  return (
    <section aria-labelledby="matrix-heading" className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2
            id="matrix-heading"
            className="text-[15px] font-semibold text-ink"
          >
            Pairwise interaction matrix
          </h2>
          <p className="mt-0.5 text-[13px] text-muted">
            All {uniquePairs.length} unique medicine{" "}
            {uniquePairs.length === 1 ? "pair" : "pairs"} across{" "}
            {matrix.medicines.length} normalised ingredients (no duplicate or
            reversed pairs).
          </p>
        </div>
      </div>

      {/* Upper-triangular grid for desktop/tablet */}
      <div className="hidden overflow-x-auto rounded-[14px] border border-hairline bg-surface sm:block">
        <table className="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr className="border-b border-hairline bg-surface-sunk">
              <th className="px-3 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted">
                Medicine
              </th>
              {matrix.medicines.map((colMed) => (
                <th
                  key={`col-${colMed}`}
                  scope="col"
                  className="px-3 py-2.5 text-center text-[12px] font-semibold text-ink"
                >
                  {formatMedicineName(colMed)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline">
            {matrix.medicines.map((rowMed, rowIdx) => (
              <tr key={`row-${rowMed}`}>
                <th
                  scope="row"
                  className="bg-surface-sunk px-3 py-2.5 text-[12.5px] font-semibold text-ink whitespace-nowrap"
                >
                  {formatMedicineName(rowMed)}
                </th>
                {matrix.medicines.map((colMed, colIdx) => {
                  if (rowIdx === colIdx) {
                    return (
                      <td
                        key={`${rowMed}-${colMed}`}
                        className="bg-surface-sunk/60 px-2.5 py-2.5 text-center text-[12px] text-muted"
                        aria-label="Same medicine"
                      >
                        —
                      </td>
                    );
                  }
                  // Upper triangle only so each pair is shown once (no mirrored duplicates)
                  if (colIdx < rowIdx) {
                    return (
                      <td
                        key={`${rowMed}-${colMed}`}
                        className="bg-bg/40 px-2.5 py-2.5 text-center text-[11px] text-muted/60"
                        aria-hidden="true"
                      >
                        ·
                      </td>
                    );
                  }

                  const entry = entryByKey.get(makeKey(rowMed, colMed));
                  if (!entry) {
                    return (
                      <td
                        key={`${rowMed}-${colMed}`}
                        className="px-2.5 py-2.5 text-center text-[12px] text-unknown-text"
                      >
                        UNKNOWN
                      </td>
                    );
                  }

                  const palette = getBadgeStyle(entry.severity, entry.status);
                  return (
                    <td
                      key={`${rowMed}-${colMed}`}
                      className="border-l border-hairline px-2.5 py-2.5 align-top"
                      style={{ backgroundColor: palette.tint }}
                    >
                      <div className="flex flex-col items-center gap-1 text-center">
                        <SeverityBadge
                          severity={entry.severity}
                          status={entry.status}
                        />
                        <span className="text-[11px] capitalize text-ink-soft">
                          {entry.confidence} conf.
                        </span>
                        <span className="text-[10.5px] capitalize text-muted">
                          Evid: {entry.evidenceCoverage}
                        </span>
                        {entry.needsReview && (
                          <span className="text-[10.5px] font-medium text-moderate-text">
                            Review
                          </span>
                        )}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Complete canonical pair table/list (always clear on mobile and detailed on desktop) */}
      <div className="overflow-x-auto rounded-[14px] border border-hairline bg-surface">
        <table className="w-full border-collapse text-left text-[13.5px]">
          <thead>
            <tr className="border-b border-hairline bg-surface-sunk text-[11px] font-semibold uppercase tracking-wider text-muted">
              <th className="px-4 py-2.5">Medicine pair</th>
              <th className="px-3 py-2.5">Severity</th>
              <th className="px-3 py-2.5">Confidence</th>
              <th className="px-3 py-2.5">Evidence</th>
              <th className="px-4 py-2.5 text-right">Review</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline">
            {uniquePairs.map((entry) => (
              <tr key={makeKey(entry.pair[0], entry.pair[1])}>
                <td className="px-4 py-3 font-medium text-ink">
                  {formatMedicineName(entry.pair[0])} +{" "}
                  {formatMedicineName(entry.pair[1])}
                </td>
                <td className="px-3 py-3">
                  <SeverityBadge
                    severity={entry.severity}
                    status={entry.status}
                  />
                </td>
                <td className="px-3 py-3">
                  <ConfidenceBadge confidence={entry.confidence} />
                </td>
                <td className="px-3 py-3">
                  <EvidenceCoverageBadge
                    status={entry.evidenceCoverage}
                    compact
                  />
                </td>
                <td className="px-4 py-3 text-right text-[12.5px]">
                  {entry.needsReview ? (
                    <span className="font-medium text-moderate-text">
                      Required
                    </span>
                  ) : (
                    <span className="text-muted">Optional</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-[12.5px] leading-[1.5] text-muted">
        Pairs marked{" "}
        <strong className="font-semibold text-unknown-text">UNKNOWN</strong>{" "}
        indicate partial evidence or conflicting signals (needs pharmacist
        review);{" "}
        <strong className="font-semibold text-moderate-text">NOT CHECKED</strong>{" "}
        means retrieval or model verification failed;{" "}
        <strong className="font-semibold text-safe-text">
          NO DOCUMENTED INTERACTION
        </strong>{" "}
        means no interaction was documented in the sources checked (absence of
        evidence is not evidence of absence).
      </p>
    </section>
  );
}
