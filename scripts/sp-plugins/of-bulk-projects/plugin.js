// Forge: create missing SP projects (OF titles / Finder-aligned names).
// Idempotent by title — always creates any title still missing.
const TITLES = [
  "30,000ft blue skies",
  "PGT"
];

async function run() {
  const existing = await PluginAPI.getAllProjects();
  const have = new Set((existing || []).map((p) => p.title));
  let created = 0;
  let skipped = 0;
  const errors = [];
  for (const title of TITLES) {
    if (have.has(title)) {
      skipped += 1;
      continue;
    }
    try {
      await PluginAPI.addProject({ title });
      have.add(title);
      created += 1;
    } catch (err) {
      errors.push(title + ': ' + (err && err.message ? err.message : String(err)));
    }
  }
  await PluginAPI.persistDataSynced(
    JSON.stringify({
      completedAt: new Date().toISOString(),
      created,
      skipped,
      errors,
      titles: TITLES,
    }),
  );
  const msg =
    'OF→SP: created ' +
    created +
    ' project(s), skipped ' +
    skipped +
    (errors.length ? ', errors ' + errors.length : '');
  console.log(msg, errors);
  PluginAPI.showSnack({
    msg,
    type: errors.length ? 'ERROR' : 'SUCCESS',
  });
}

run().catch((err) => {
  console.error('of-bulk-projects failed', err);
  PluginAPI.showSnack({
    msg: 'OF bulk projects failed: ' + (err && err.message ? err.message : String(err)),
    type: 'ERROR',
  });
});
