# Notes for the agent

- First write a test that reproduces the error and fails, then make the smallest fix that makes it pass.
- Use the test framework already in `package.json` (Jest, Vitest, Mocha or `node:test`). Follow the existing file naming (`*.test.js`, `*.spec.ts`, or `__tests__/`).
- In TypeScript projects, keep types correct; do not use `any` or `@ts-ignore` to hide the error.
- Do not change exported function names, API routes, or response fields.
- Do not add or upgrade dependencies, and do not edit `package-lock.json`.
- Run `npm test` before you finish; every test must pass.
- Add your own repo-specific notes below.
