(() => {
  const replay = document.getElementById("handoff-replay");
  const { features, observations, metadataOrder, source, drift } = JSON.parse(
    document.getElementById("handoff-replay-data").textContent,
  );
  const matrixTable = replay.querySelector(".replay-matrix");
  const bindingTable = replay.querySelector(".replay-binding");

  function addRow(section, values, columnHeaders = false) {
    const row = section.insertRow();
    values.forEach((value, index) => {
      const cell = document.createElement(columnHeaders || index === 0 ? "th" : "td");
      if (columnHeaders || index === 0) cell.scope = columnHeaders ? "col" : "row";
      cell.textContent = value;
      row.append(cell);
    });
    return row;
  }

  function sum(counts) {
    return counts.reduce((total, count) => total + count, 0);
  }

  function showCounts() {
    const matrix = replay.querySelector('[name="replay-export"]:checked').value === "drift" ? drift : source;
    const columns = observations.map((_, index) => sum(matrix.map((counts) => counts[index])));
    let changes = 0;
    matrixTable.tBodies[0].replaceChildren();
    matrix.forEach((counts, rowIndex) => {
      const row = addRow(matrixTable.tBodies[0], [features[rowIndex], ...counts, sum(counts)]);
      counts.forEach((count, colIndex) => {
        const original = source[rowIndex][colIndex];
        if (count !== original) {
          const cell = row.cells[colIndex + 1];
          cell.textContent = `${original} → ${count}`;
          cell.classList.add("replay-change");
          changes++;
        }
      });
    });
    matrixTable.tFoot.replaceChildren();
    addRow(matrixTable.tFoot, ["Total", ...columns, sum(columns)]);
    const size = features.length * observations.length;
    replay.querySelector("#replay-count-status").textContent = changes
      ? `${changes} of ${size} entries differ. All feature and observation totals match.`
      : `All ${size} labeled counts and their totals match.`;
  }

  function showBindings() {
    const positional = replay.querySelector('[name="replay-binding"]:checked').value === "positional";
    const section = bindingTable.tBodies[0];
    section.replaceChildren();
    let mismatches = 0;
    observations.forEach((matrixId, index) => {
      const metadataId = positional ? metadataOrder[index] : metadataOrder.find((id) => id === matrixId);
      const mismatch = metadataId !== matrixId;
      const row = addRow(section, [matrixId, metadataId, mismatch ? "Mismatch" : "Match"]);
      if (mismatch) {
        row.lastElementChild.classList.add("replay-change");
        mismatches++;
      }
    });
    replay.querySelector("#replay-binding-status").textContent = mismatches
      ? `${mismatches} of ${observations.length} rows attach to a different observation.`
      : `All ${observations.length} rows attach to the matching observation.`;
  }

  addRow(matrixTable.tHead, ["Feature", ...observations, "Total"], true);
  showCounts();
  showBindings();
  replay.addEventListener("change", (event) => {
    if (event.target.name === "replay-export") showCounts();
    if (event.target.name === "replay-binding") showBindings();
  });
  replay.querySelector(".replay-fallback").hidden = true;
  replay.querySelector(".replay-live").hidden = false;
})();
