// Curated examples based on backend/tests/fixtures. No requests or live AI calls.
const examples = [
  [
    'api',
    'Python tests',
    'Run pytest',
    'test_failure',
    'FAILED tests/test_api.py::test_list_pagination\ntests/test_api.py:58\nAssertionError: assert 7 == 10',
    'The pagination test expected ten records. The API returned seven.',
    'Check the number of records in the fixture and the endpoint’s page size. Rerun test_list_pagination before changing the assertion.',
  ],
  [
    'web',
    'Frontend build',
    'Install packages',
    'dependency_error',
    'npm ERR! ERESOLVE unable to resolve dependency tree\nFound: react@19.0.0\npeer react@"^16.8.0 || ^17.0.0 || ^18.0.0" from react-beautiful-dnd@13.1.1',
    'The drag-and-drop package declares support through React 18. The project uses React 19.',
    'Choose a compatible drag-and-drop library or align the React version with the supported range. Regenerate the lockfile and verify a clean install.',
  ],
  [
    'ui',
    'Type checks',
    'Compile TypeScript',
    'lint_type_error',
    'src/components/Table.tsx(14,7): error TS2322\nsrc/api/client.ts(31,18): error TS2339',
    'The table assignment has an incompatible type. The API client also reads a property missing from its declared response.',
    'Compare the table props with their inputs and verify the response shape before reading items. Run the type checker again.',
  ],
]
export const exampleRuns = examples.map(([repo, workflow, step, tag, log, cause, fix], index) => ({
  id: index + 1,
  repo_full_name: 'example/' + repo,
  workflow_name: workflow,
  head_branch: 'main',
  status: 'analysed',
  failed_jobs: [
    {
      id: index + 1,
      job_name: workflow,
      failed_step: step,
      failure_tag: tag,
      log_excerpt: log,
      ai_analysis: { provider: 'Illustrative analysis', root_cause: cause, suggested_fix: fix },
    },
  ],
}))
